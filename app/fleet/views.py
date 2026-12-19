"""Представления (views) веб-интерфейса ScootFleet."""

import json

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from . import services
from .context_processors import DEMO_ACCOUNTS, get_user_role
from .decorators import role_required
from .forms import (
    MaintenanceTicketCompleteForm,
    MaintenanceTicketCreateForm,
    RentalOrderForm,
    ReturnScooterForm,
    TelemetrySimForm,
)
from .models import (
    AddonOption,
    Hub,
    MaintenanceTicket,
    NotificationLog,
    RentalOrder,
    Scooter,
    Tariff,
    UserProfile,
)


def _build_pricing_json() -> tuple[str, str]:
    """Готовит JSON-справочники тарифов и опций для клиентского предпросмотра цены."""
    tariffs_data = {
        str(t.id): {
            'id': t.id,
            'name': t.name,
            'duration_days': t.duration_days,
            'base_price': float(t.base_price),
            'overdue_daily_fee': float(t.overdue_daily_fee),
            'deposit_amount': float(t.deposit_amount),
        }
        for t in Tariff.objects.all()
    }
    addons_data = {
        str(a.id): {
            'id': a.id,
            'name': a.name,
            'price': float(a.price),
        }
        for a in AddonOption.objects.all()
    }
    return json.dumps(tariffs_data, ensure_ascii=False), json.dumps(addons_data, ensure_ascii=False)


def home(request):
    """Главная страница сервиса с обзорной сводкой и быстрым переключением демо-ролей."""
    fleet_counts = {
        'total': Scooter.objects.count(),
        'available': Scooter.objects.filter(status=Scooter.Status.AVAILABLE).count(),
        'reserved': Scooter.objects.filter(status=Scooter.Status.RESERVED).count(),
        'rented': Scooter.objects.filter(status=Scooter.Status.RENTED).count(),
        'maintenance': Scooter.objects.filter(status=Scooter.Status.MAINTENANCE).count(),
    }
    tariffs = Tariff.objects.all()
    addons = AddonOption.objects.all()
    hubs = Hub.objects.annotate(
        total_scooters=Count('scooters'),
        available_scooters=Count('scooters', filter=Q(scooters__status=Scooter.Status.AVAILABLE)),
    )
    return render(
        request,
        'fleet/home.html',
        {
            'fleet_counts': fleet_counts,
            'tariffs': tariffs,
            'addons': addons,
            'hubs': hubs,
        },
    )


def login_view(request):
    """Страница входа в систему с формой логина и панелью быстрого демо-доступа."""
    next_url = request.GET.get('next') or request.POST.get('next') or ''
    error_message = None

    if request.method == 'POST':
        username = (request.POST.get('username') or '').strip()
        password = request.POST.get('password') or ''
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            messages.success(request, f'Вы вошли как {user.get_full_name() or user.username}.')
            if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
                return redirect(next_url)
            role = get_user_role(user)
            role_redirects = {
                UserProfile.Role.COURIER: 'fleet:courier',
                UserProfile.Role.DISPATCHER: 'fleet:dispatcher',
                UserProfile.Role.MECHANIC: 'fleet:mechanic',
                UserProfile.Role.ADMIN: 'fleet:analytics',
            }
            return redirect(role_redirects.get(role, 'fleet:home'))
        error_message = 'Неверный логин или пароль. Для демо-входа используйте панель ролей ниже.'

    return render(
        request,
        'fleet/login.html',
        {
            'next_url': next_url,
            'error_message': error_message,
        },
    )


@require_POST
def demo_login_view(request):
    """Быстрый 1-кликовый вход под демо-ролью для тестирования и защиты проекта."""
    username = (request.POST.get('username') or '').strip()
    allowed_usernames = {item['username']: item for item in DEMO_ACCOUNTS}

    if username not in allowed_usernames:
        messages.error(request, 'Неизвестный демо-аккаунт.')
        return redirect('fleet:home')

    user = User.objects.filter(username=username).first()
    if user is None:
        messages.error(
            request,
            'Демо-пользователи не найдены в БД. Выполните команду seed_demo.',
        )
        return redirect('fleet:home')

    login(request, user)
    account_meta = allowed_usernames[username]
    messages.success(
        request,
        f'Активна демо-роль: {account_meta["label"]} ({user.username}).',
    )

    next_url = (request.POST.get('next') or '').strip()
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return redirect(next_url)

    return redirect(account_meta['target'])


@require_POST
def logout_view(request):
    """Выход из текущей учётной записи."""
    logout(request)
    messages.info(request, 'Вы вышли из системы.')
    return redirect('fleet:home')


def catalog(request):
    """Каталог электросамокатов с фильтрацией по хабу, заряду АКБ, статусу и предпросмотром цены."""
    scooters = Scooter.objects.select_related('hub').all()
    hub_id = request.GET.get('hub', '').strip()
    min_battery = request.GET.get('min_battery', '').strip()
    status_filter = request.GET.get('status', '').strip()

    if hub_id.isdigit():
        scooters = scooters.filter(hub_id=int(hub_id))

    if min_battery.isdigit():
        battery_threshold = max(0, min(100, int(min_battery)))
        scooters = scooters.filter(battery_pct__gte=battery_threshold)

    valid_statuses = {choice[0] for choice in Scooter.Status.choices}
    if status_filter in valid_statuses:
        scooters = scooters.filter(status=status_filter)

    tariffs = Tariff.objects.all()
    addons = AddonOption.objects.all()
    tariffs_json, addons_json = _build_pricing_json()

    return render(
        request,
        'fleet/catalog.html',
        {
            'scooters': scooters,
            'hubs': Hub.objects.all(),
            'status_choices': Scooter.Status.choices,
            'selected_hub': hub_id,
            'selected_min_battery': min_battery,
            'selected_status': status_filter,
            'tariffs': tariffs,
            'addons': addons,
            'tariffs_json': tariffs_json,
            'addons_json': addons_json,
        },
    )


@role_required(UserProfile.Role.COURIER)
def rent_scooter(request, scooter_id: int):
    """Пошаговое оформление брони/аренды самоката курьером."""
    scooter = get_object_or_404(Scooter.objects.select_related('hub'), pk=scooter_id)
    tariffs = Tariff.objects.all()
    addons = AddonOption.objects.all()
    tariffs_json, addons_json = _build_pricing_json()

    if request.method == 'POST':
        form = RentalOrderForm(request.POST)
        if form.is_valid():
            try:
                order = services.create_rental_order(
                    courier=request.user,
                    scooter=scooter,
                    tariff=form.cleaned_data['tariff'],
                    addons=form.cleaned_data['addons'],
                    start_date=form.cleaned_data['start_date'],
                    units=form.cleaned_data['units'],
                    pdn_consent_accepted=form.cleaned_data['pdn_consent_accepted'],
                    payment_confirmed=form.cleaned_data['payment_confirmed'],
                )
            except ValidationError as exc:
                form.add_error(None, '; '.join(exc.messages))
            else:
                messages.success(
                    request,
                    f'Бронь #{order.id} на самокат {scooter.inventory_code} оформлена и оплачена (заглушка).',
                )
                return redirect('fleet:courier')
    else:
        initial = {}
        first_tariff = tariffs.first()
        if first_tariff:
            initial['tariff'] = first_tariff.id
        form = RentalOrderForm(initial=initial)

    return render(
        request,
        'fleet/rent.html',
        {
            'scooter': scooter,
            'form': form,
            'tariffs': tariffs,
            'addons': addons,
            'tariffs_json': tariffs_json,
            'addons_json': addons_json,
        },
    )


@role_required(UserProfile.Role.COURIER)
def courier_cabinet(request):
    """Личный кабинет курьера: текущие брони/аренды, чеки-заглушки и заявки на поломку."""
    orders_qs = (
        RentalOrder.objects.filter(courier=request.user)
        .select_related('scooter', 'scooter__hub', 'tariff')
        .prefetch_related('addons', 'maintenance_tickets')
    )
    active_orders = orders_qs.filter(
        status__in=[RentalOrder.Status.RESERVED, RentalOrder.Status.ACTIVE]
    )
    past_orders = orders_qs.filter(
        status__in=[RentalOrder.Status.RETURNED, RentalOrder.Status.CANCELLED]
    )
    notifications = NotificationLog.objects.filter(recipient=request.user)[:15]
    issue_form = MaintenanceTicketCreateForm()

    return render(
        request,
        'fleet/courier.html',
        {
            'active_orders': active_orders,
            'past_orders': past_orders,
            'notifications': notifications,
            'issue_form': issue_form,
        },
    )


@role_required(UserProfile.Role.COURIER)
@require_POST
def courier_cancel_order(request, order_id: int):
    """Отмена неполученной брони курьером."""
    order = get_object_or_404(RentalOrder.objects.select_related('scooter'), pk=order_id)
    if order.courier_id != request.user.id and get_user_role(request.user) != UserProfile.Role.ADMIN:
        raise PermissionDenied('Вы можете отменять только собственные заказы.')

    try:
        services.cancel_rental_order(order, actor=request.user)
    except ValidationError as exc:
        messages.error(request, '; '.join(exc.messages))
    else:
        messages.info(request, f'Бронь #{order.id} отменена.')

    return redirect('fleet:courier')


@role_required(UserProfile.Role.COURIER)
@require_POST
def courier_report_issue(request, order_id: int):
    """Создание заявки на поломку/ТО курьером по текущей аренде."""
    order = get_object_or_404(RentalOrder.objects.select_related('scooter'), pk=order_id)
    if order.courier_id != request.user.id and get_user_role(request.user) != UserProfile.Role.ADMIN:
        raise PermissionDenied('Вы можете сообщить о поломке только по собственному заказу.')

    form = MaintenanceTicketCreateForm(request.POST)
    if not form.is_valid():
        messages.error(request, 'Укажите тип проблемы и корректное описание неисправности.')
        return redirect('fleet:courier')

    try:
        ticket = services.create_maintenance_ticket(
            scooter=order.scooter,
            reporter=request.user,
            issue_type=form.cleaned_data['issue_type'],
            description=form.cleaned_data['description'],
            related_order=order,
        )
    except ValidationError as exc:
        messages.error(request, '; '.join(exc.messages))
    else:
        messages.warning(
            request,
            f'Заявка ТО #{ticket.id} по самокату {order.scooter.inventory_code} отправлена механику.',
        )

    return redirect('fleet:courier')


@role_required(UserProfile.Role.DISPATCHER)
def dispatcher_cabinet(request):
    """Кабинет диспетчера парка: выдача, приёмка возврата с просрочкой, отправка на ТО и журнал уведомлений."""
    open_orders = (
        RentalOrder.objects.filter(
            status__in=[RentalOrder.Status.RESERVED, RentalOrder.Status.ACTIVE]
        )
        .select_related('courier', 'scooter', 'scooter__hub', 'tariff')
        .prefetch_related('addons')
        .order_by('status', 'planned_end_date', '-id')
    )
    recent_orders = (
        RentalOrder.objects.filter(
            status__in=[RentalOrder.Status.RETURNED, RentalOrder.Status.CANCELLED]
        )
        .select_related('courier', 'scooter', 'tariff')
        .order_by('-actual_end_date', '-id')[:12]
    )
    available_scooters = Scooter.objects.filter(
        status=Scooter.Status.AVAILABLE
    ).select_related('hub')
    notifications = NotificationLog.objects.select_related('recipient')[:20]

    today = timezone.localdate()
    kpis = {
        'reserved': RentalOrder.objects.filter(status=RentalOrder.Status.RESERVED).count(),
        'active': RentalOrder.objects.filter(status=RentalOrder.Status.ACTIVE).count(),
        'overdue': RentalOrder.objects.filter(
            status=RentalOrder.Status.ACTIVE,
            planned_end_date__lt=today,
        ).count(),
        'maintenance': Scooter.objects.filter(status=Scooter.Status.MAINTENANCE).count(),
    }

    return render(
        request,
        'fleet/dispatcher.html',
        {
            'open_orders': open_orders,
            'recent_orders': recent_orders,
            'available_scooters': available_scooters,
            'notifications': notifications,
            'kpis': kpis,
            'today_iso': today.isoformat(),
            'issue_types': MaintenanceTicket.IssueType.choices,
        },
    )


@role_required(UserProfile.Role.DISPATCHER)
@require_POST
def dispatcher_issue_order(request, order_id: int):
    """Выдача самоката курьеру диспетчером по подтверждённой брони."""
    order = get_object_or_404(RentalOrder.objects.select_related('scooter'), pk=order_id)
    try:
        services.issue_scooter(order=order, dispatcher=request.user)
    except ValidationError as exc:
        messages.error(request, '; '.join(exc.messages))
    else:
        messages.success(
            request,
            f'Самокат {order.scooter.inventory_code} выдан по заказу #{order.id}.',
        )
    return redirect('fleet:dispatcher')


@role_required(UserProfile.Role.DISPATCHER)
@require_POST
def dispatcher_return_order(request, order_id: int):
    """Приёмка возврата самоката диспетчером с расчётом просрочки и постановкой на ТО при необходимости."""
    order = get_object_or_404(RentalOrder.objects.select_related('scooter'), pk=order_id)
    form = ReturnScooterForm(request.POST)

    if not form.is_valid():
        messages.error(request, 'Проверьте корректность даты возврата и параметров приёмки.')
        return redirect('fleet:dispatcher')

    try:
        updated_order = services.return_scooter(
            order=order,
            actual_end_date=form.cleaned_data.get('actual_end_date') or timezone.localdate(),
            send_to_maintenance=bool(form.cleaned_data.get('send_to_maintenance')),
            dispatcher=request.user,
            trip_km=form.cleaned_data.get('trip_km') or 0,
            battery_pct=form.cleaned_data.get('battery_pct'),
            issue_notes=form.cleaned_data.get('issue_notes') or '',
        )
    except ValidationError as exc:
        messages.error(request, '; '.join(exc.messages))
    else:
        updated_order.scooter.refresh_from_db()
        fee_info = (
            f' Штраф за просрочку: {updated_order.overdue_fee} ₽.'
            if updated_order.overdue_fee > 0
            else ''
        )
        messages.success(
            request,
            f'Возврат по заказу #{updated_order.id} принят. '
            f'Статус самоката: «{updated_order.scooter.get_status_display()}».{fee_info}',
        )

    return redirect('fleet:dispatcher')


@role_required(UserProfile.Role.DISPATCHER)
@require_POST
def dispatcher_send_to_maintenance(request, scooter_id: int):
    """Принудительный перевод доступного самоката на ТО диспетчером."""
    scooter = get_object_or_404(Scooter, pk=scooter_id)
    reason = (request.POST.get('description') or '').strip() or 'Плановый осмотр по инициативе диспетчера.'
    issue_type = request.POST.get('issue_type') or MaintenanceTicket.IssueType.SCHEDULED_TO
    try:
        ticket = services.create_maintenance_ticket(
            scooter=scooter,
            reporter=request.user,
            issue_type=issue_type,
            description=reason,
        )
    except ValidationError as exc:
        messages.error(request, '; '.join(exc.messages))
    else:
        messages.warning(
            request,
            f'Самокат {scooter.inventory_code} переведён на ТО (заявка #{ticket.id}).',
        )
    return redirect('fleet:dispatcher')


@role_required(UserProfile.Role.MECHANIC)
def mechanic_cabinet(request):
    """Кабинет механика сервиса: очередь заявок ТО, приём в работу и выпуск в строй."""
    open_tickets = (
        MaintenanceTicket.objects.filter(
            status__in=[MaintenanceTicket.Status.NEW, MaintenanceTicket.Status.IN_PROGRESS]
        )
        .select_related('scooter', 'scooter__hub', 'reporter', 'mechanic', 'related_order')
        .order_by('status', '-created_at')
    )
    done_tickets = (
        MaintenanceTicket.objects.filter(status=MaintenanceTicket.Status.DONE)
        .select_related('scooter', 'reporter', 'mechanic')
        .order_by('-closed_at', '-id')[:12]
    )
    maintenance_scooters = Scooter.objects.filter(
        status=Scooter.Status.MAINTENANCE
    ).select_related('hub')

    return render(
        request,
        'fleet/mechanic.html',
        {
            'open_tickets': open_tickets,
            'done_tickets': done_tickets,
            'maintenance_scooters': maintenance_scooters,
            'complete_form': MaintenanceTicketCompleteForm(),
        },
    )


@role_required(UserProfile.Role.MECHANIC)
@require_POST
def mechanic_take_ticket(request, ticket_id: int):
    """Взятие заявки ТО в работу механиком."""
    ticket = get_object_or_404(MaintenanceTicket.objects.select_related('scooter'), pk=ticket_id)
    try:
        services.take_ticket(ticket=ticket, mechanic=request.user)
    except ValidationError as exc:
        messages.error(request, '; '.join(exc.messages))
    else:
        messages.info(
            request,
            f'Заявка #{ticket.id} ({ticket.scooter.inventory_code}) взята в работу.',
        )
    return redirect('fleet:mechanic')


@role_required(UserProfile.Role.MECHANIC)
@require_POST
def mechanic_complete_ticket(request, ticket_id: int):
    """Завершение ремонта/ТО с обнулением пробега до ТО и возвратом самоката в строй."""
    ticket = get_object_or_404(MaintenanceTicket.objects.select_related('scooter'), pk=ticket_id)
    form = MaintenanceTicketCompleteForm(request.POST)
    if not form.is_valid():
        messages.error(request, 'Укажите корректный заряд АКБ (0–100%).')
        return redirect('fleet:mechanic')

    try:
        completed = services.complete_ticket(
            ticket=ticket,
            mechanic=request.user,
            resolution_notes=form.cleaned_data.get('resolution_notes') or '',
            battery_pct=form.cleaned_data['battery_pct'],
        )
    except ValidationError as exc:
        messages.error(request, '; '.join(exc.messages))
    else:
        completed.scooter.refresh_from_db()
        messages.success(
            request,
            f'Заявка #{completed.id} закрыта. Самокат {completed.scooter.inventory_code} '
            f'теперь в статусе «{completed.scooter.get_status_display()}» (АКБ {completed.scooter.battery_pct}%).',
        )
    return redirect('fleet:mechanic')


@login_required
def telemetry_simulator(request):
    """Симулятор IoT-телеметрии (заглушка датчиков АКБ и одометра)."""
    if request.method == 'POST':
        form = TelemetrySimForm(request.POST)
        if form.is_valid():
            try:
                updated_scooter, triggered = services.simulate_telemetry_update(
                    scooter=form.cleaned_data['scooter'],
                    actor=request.user,
                    battery_pct=form.cleaned_data['battery_pct'],
                    add_km=form.cleaned_data['add_km'],
                )
            except ValidationError as exc:
                form.add_error(None, '; '.join(exc.messages))
            else:
                if triggered:
                    messages.warning(
                        request,
                        f'Пакет телеметрии применён к {updated_scooter.inventory_code}: '
                        f'достигнут порог ТО/разряда! Создано уведомление и заявка ТО.',
                    )
                else:
                    messages.success(
                        request,
                        f'Телеметрия {updated_scooter.inventory_code} обновлена: '
                        f'АКБ {updated_scooter.battery_pct}%, пробег с ТО '
                        f'{updated_scooter.km_since_service}/{updated_scooter.service_interval_km} км.',
                    )
                return redirect('fleet:telemetry_sim')
    else:
        initial = {}
        candidate = (
            Scooter.objects.filter(status=Scooter.Status.AVAILABLE)
            .order_by('-km_since_service')
            .first()
        )
        if candidate:
            initial = {
                'scooter': candidate.id,
                'battery_pct': max(10, candidate.battery_pct - 20),
                'add_km': max(40, candidate.km_until_service),
            }
        form = TelemetrySimForm(initial=initial)

    scooters = Scooter.objects.select_related('hub').exclude(status=Scooter.Status.RETIRED)
    iot_logs = NotificationLog.objects.filter(
        message__icontains='IoT'
    ).select_related('recipient')[:10]

    return render(
        request,
        'fleet/telemetry_sim.html',
        {
            'form': form,
            'scooters': scooters,
            'iot_logs': iot_logs,
        },
    )


@login_required
def analytics_view(request):
    """Каркас страницы аналитики парка (задел Итерации 4 с TODO-расширением)."""
    # TODO(team): добавить графики загрузки и выгрузку CSV под требования преподавателя
    total_scooters = Scooter.objects.count()
    status_breakdown = [
        {
            'code': code,
            'label': label,
            'count': Scooter.objects.filter(status=code).count(),
        }
        for code, label in Scooter.Status.choices
    ]

    valid_orders = RentalOrder.objects.exclude(status=RentalOrder.Status.CANCELLED)
    revenue_agg = valid_orders.aggregate(
        total_revenue=Sum('final_total'),
        total_overdue=Sum('overdue_fee'),
        total_deposits=Sum('deposit_amount'),
        orders_count=Count('id'),
    )
    order_status_breakdown = [
        {
            'code': code,
            'label': label,
            'count': RentalOrder.objects.filter(status=code).count(),
        }
        for code, label in RentalOrder.Status.choices
    ]
    hub_stats = Hub.objects.annotate(
        total_scooters=Count('scooters'),
        available_scooters=Count('scooters', filter=Q(scooters__status=Scooter.Status.AVAILABLE)),
        rented_scooters=Count('scooters', filter=Q(scooters__status=Scooter.Status.RENTED)),
        maintenance_scooters=Count('scooters', filter=Q(scooters__status=Scooter.Status.MAINTENANCE)),
    )
    ticket_stats = {
        'new': MaintenanceTicket.objects.filter(status=MaintenanceTicket.Status.NEW).count(),
        'in_progress': MaintenanceTicket.objects.filter(status=MaintenanceTicket.Status.IN_PROGRESS).count(),
        'done': MaintenanceTicket.objects.filter(status=MaintenanceTicket.Status.DONE).count(),
    }

    return render(
        request,
        'fleet/analytics.html',
        {
            'total_scooters': total_scooters,
            'status_breakdown': status_breakdown,
            'revenue_agg': revenue_agg,
            'order_status_breakdown': order_status_breakdown,
            'hub_stats': hub_stats,
            'ticket_stats': ticket_stats,
        },
    )
