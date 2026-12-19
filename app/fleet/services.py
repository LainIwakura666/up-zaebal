"""Сервисный слой предметной логики аренды, диспетчеризации и ТО ScootFleet."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Iterable

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import (
    AddonOption,
    MaintenanceTicket,
    NotificationLog,
    RentalOrder,
    Scooter,
    Tariff,
)

LOW_BATTERY_THRESHOLD_PCT = 20


@dataclass(frozen=True)
class RentalQuote:
    """Результат серверного расчёта стоимости аренды."""

    base_total: Decimal
    addons_total: Decimal
    deposit_amount: Decimal
    total: Decimal
    total_with_deposit: Decimal
    duration_days: int
    units: int


def send_mock_notification(
    recipient,
    message: str,
    channel: str = NotificationLog.Channel.SMS_MOCK,
) -> NotificationLog:
    """Записывает уведомление-заглушку в журнал NotificationLog."""
    # TODO(team): заменить заглушку на интеграцию с реальным SMS-шлюзом и Telegram Bot API
    return NotificationLog.objects.create(
        recipient=recipient,
        channel=channel,
        message=message,
    )


def calculate_rental_quote(
    tariff: Tariff,
    days_or_units: int = 1,
    addons: Iterable[AddonOption] | None = None,
) -> RentalQuote:
    """Выполняет серверный расчёт стоимости аренды, опций и возвратного залога."""
    try:
        units = int(days_or_units)
    except (TypeError, ValueError) as exc:
        raise ValidationError('Количество периодов аренды должно быть целым числом.') from exc

    if units < 1:
        raise ValidationError('Количество периодов аренды должно быть не меньше 1.')

    addons_list = list(addons or [])
    base_total = (Decimal(tariff.base_price) * Decimal(units)).quantize(Decimal('0.01'))
    addons_total = sum(
        (Decimal(addon.price) for addon in addons_list),
        Decimal('0.00'),
    ).quantize(Decimal('0.01'))
    deposit_amount = Decimal(tariff.deposit_amount).quantize(Decimal('0.01'))

    # TODO(team): добавить расчёт скидки лояльности для постоянных курьеров (например, -5% после 5 аренд)
    total = (base_total + addons_total).quantize(Decimal('0.01'))
    total_with_deposit = (total + deposit_amount).quantize(Decimal('0.01'))
    duration_days = tariff.duration_days * units

    return RentalQuote(
        base_total=base_total,
        addons_total=addons_total,
        deposit_amount=deposit_amount,
        total=total,
        total_with_deposit=total_with_deposit,
        duration_days=duration_days,
        units=units,
    )


def create_rental_order(
    courier,
    scooter: Scooter,
    tariff: Tariff,
    addons: Iterable[AddonOption] | None = None,
    start_date: date | None = None,
    units: int = 1,
    pdn_consent_accepted: bool = False,
    payment_confirmed: bool = True,
) -> RentalOrder:
    """Создаёт бронь аренды в транзакции с защитой от двойного бронирования и проверкой 152-ФЗ."""
    if not pdn_consent_accepted:
        raise ValidationError(
            'Для оформления аренды необходимо подтвердить согласие на обработку ПДн (152-ФЗ).'
        )
    if not payment_confirmed:
        raise ValidationError('Необходимо подтвердить оплату (демо-заглушка).')

    start = start_date or timezone.localdate()
    addons_list = list(addons or [])
    quote = calculate_rental_quote(tariff=tariff, days_or_units=units, addons=addons_list)
    planned_end_date = start + timedelta(days=quote.duration_days)

    with transaction.atomic():
        locked_scooter = Scooter.objects.select_for_update().get(pk=scooter.pk)
        if locked_scooter.status != Scooter.Status.AVAILABLE:
            raise ValidationError(
                f'Самокат {locked_scooter.inventory_code} недоступен для бронирования '
                f'(текущий статус: «{locked_scooter.get_status_display()}»).'
            )

        has_open_order = RentalOrder.objects.filter(
            scooter=locked_scooter,
            status__in=[RentalOrder.Status.RESERVED, RentalOrder.Status.ACTIVE],
        ).exists()
        if has_open_order:
            raise ValidationError(
                f'Самокат {locked_scooter.inventory_code} уже закреплён за активной или забронированной арендой.'
            )

        order = RentalOrder.objects.create(
            courier=courier,
            scooter=locked_scooter,
            tariff=tariff,
            units_count=quote.units,
            start_date=start,
            planned_end_date=planned_end_date,
            base_total=quote.base_total,
            addons_total=quote.addons_total,
            deposit_amount=quote.deposit_amount,
            overdue_fee=Decimal('0.00'),
            final_total=quote.total,
            payment_mock_status=RentalOrder.PaymentMockStatus.PAID_MOCK,
            pdn_consent_accepted=True,
            status=RentalOrder.Status.RESERVED,
        )
        if addons_list:
            order.addons.set(addons_list)

        locked_scooter.status = Scooter.Status.RESERVED
        locked_scooter.save(update_fields=['status'])

        send_mock_notification(
            recipient=courier,
            channel=NotificationLog.Channel.SMS_MOCK,
            message=(
                f'Бронь #{order.id} подтверждена: самокат {locked_scooter.inventory_code} '
                f'({locked_scooter.hub.name}), период {start:%d.%m.%Y}—{planned_end_date:%d.%m.%Y}. '
                f'Оплачено (заглушка): {quote.total_with_deposit} ₽ (вкл. залог {quote.deposit_amount} ₽).'
            ),
        )

    return order


def issue_scooter(order: RentalOrder, dispatcher) -> RentalOrder:
    """Переводит бронь в активную аренду при выдаче самоката диспетчером."""
    with transaction.atomic():
        locked_order = RentalOrder.objects.select_for_update().select_related(
            'scooter', 'courier'
        ).get(pk=order.pk)
        locked_scooter = Scooter.objects.select_for_update().get(pk=locked_order.scooter_id)

        if locked_order.status != RentalOrder.Status.RESERVED:
            raise ValidationError(
                f'Выдача невозможна: заказ #{locked_order.id} находится в статусе '
                f'«{locked_order.get_status_display()}».'
            )
        if locked_scooter.status != Scooter.Status.RESERVED:
            raise ValidationError(
                f'Самокат {locked_scooter.inventory_code} не находится в статусе «Забронирован».'
            )

        locked_order.status = RentalOrder.Status.ACTIVE
        locked_order.save(update_fields=['status'])

        locked_scooter.status = Scooter.Status.RENTED
        locked_scooter.save(update_fields=['status'])

        send_mock_notification(
            recipient=locked_order.courier,
            channel=NotificationLog.Channel.TG_MOCK,
            message=(
                f'Самокат {locked_scooter.inventory_code} выдан по заказу #{locked_order.id} '
                f'(диспетчер: {dispatcher.username}). Плановый возврат: '
                f'{locked_order.planned_end_date:%d.%m.%Y}.'
            ),
        )

    return locked_order


def return_scooter(
    order: RentalOrder,
    actual_end_date: date | None = None,
    send_to_maintenance: bool = False,
    dispatcher=None,
    trip_km: int = 0,
    battery_pct: int | None = None,
    issue_notes: str = '',
) -> RentalOrder:
    """Принимает возврат самоката, рассчитывает просрочку и определяет необходимость ТО."""
    return_date = actual_end_date or timezone.localdate()
    if trip_km < 0:
        raise ValidationError('Пробег за аренду не может быть отрицательным.')
    if battery_pct is not None and not (0 <= battery_pct <= 100):
        raise ValidationError('Уровень заряда АКБ должен быть в диапазоне от 0 до 100%.')

    with transaction.atomic():
        locked_order = RentalOrder.objects.select_for_update().select_related(
            'scooter', 'tariff', 'courier'
        ).get(pk=order.pk)
        locked_scooter = Scooter.objects.select_for_update().get(pk=locked_order.scooter_id)

        if locked_order.status != RentalOrder.Status.ACTIVE:
            raise ValidationError(
                f'Принять возврат можно только для активной аренды (текущий статус: '
                f'«{locked_order.get_status_display()}»).'
            )

        if return_date > locked_order.planned_end_date:
            overdue_days = (return_date - locked_order.planned_end_date).days
            overdue_fee = (
                Decimal(overdue_days) * Decimal(locked_order.tariff.overdue_daily_fee)
            ).quantize(Decimal('0.01'))
        else:
            overdue_days = 0
            overdue_fee = Decimal('0.00')

        locked_order.actual_end_date = return_date
        locked_order.overdue_fee = overdue_fee
        locked_order.final_total = (
            Decimal(locked_order.base_total)
            + Decimal(locked_order.addons_total)
            + overdue_fee
        ).quantize(Decimal('0.01'))
        locked_order.status = RentalOrder.Status.RETURNED
        locked_order.save(
            update_fields=['actual_end_date', 'overdue_fee', 'final_total', 'status']
        )

        if trip_km > 0:
            locked_scooter.mileage_km += int(trip_km)
            locked_scooter.km_since_service += int(trip_km)
        if battery_pct is not None:
            locked_scooter.battery_pct = int(battery_pct)

        has_open_ticket = MaintenanceTicket.objects.filter(
            scooter=locked_scooter,
            status__in=[MaintenanceTicket.Status.NEW, MaintenanceTicket.Status.IN_PROGRESS],
        ).exists()

        # TODO(team): вынести порог критического разряда АКБ (20%) в настройки парка или модели самокатов
        requires_maintenance = (
            send_to_maintenance
            or has_open_ticket
            or locked_scooter.km_since_service >= locked_scooter.service_interval_km
            or locked_scooter.battery_pct < LOW_BATTERY_THRESHOLD_PCT
        )

        if requires_maintenance:
            locked_scooter.status = Scooter.Status.MAINTENANCE
            if not has_open_ticket:
                if locked_scooter.km_since_service >= locked_scooter.service_interval_km:
                    auto_issue = MaintenanceTicket.IssueType.SCHEDULED_TO
                    auto_desc = (
                        f'Плановое ТО при возврате заказа #{locked_order.id}: '
                        f'пробег {locked_scooter.km_since_service}/{locked_scooter.service_interval_km} км.'
                    )
                elif locked_scooter.battery_pct < LOW_BATTERY_THRESHOLD_PCT:
                    auto_issue = MaintenanceTicket.IssueType.BATTERY
                    auto_desc = (
                        f'Низкий заряд АКБ ({locked_scooter.battery_pct}%) при возврате '
                        f'заказа #{locked_order.id}.'
                    )
                else:
                    auto_issue = MaintenanceTicket.IssueType.OTHER
                    auto_desc = issue_notes.strip() or (
                        f'Направлен диспетчером на осмотр после возврата заказа #{locked_order.id}.'
                    )

                MaintenanceTicket.objects.create(
                    scooter=locked_scooter,
                    related_order=locked_order,
                    reporter=dispatcher or locked_order.courier,
                    issue_type=auto_issue,
                    description=auto_desc,
                    status=MaintenanceTicket.Status.NEW,
                )
        else:
            locked_scooter.status = Scooter.Status.AVAILABLE

        locked_scooter.save(
            update_fields=['mileage_km', 'km_since_service', 'battery_pct', 'status']
        )

        overdue_note = (
            f' Начислена доплата за просрочку ({overdue_days} дн.): {overdue_fee} ₽.'
            if overdue_fee > 0
            else ''
        )
        send_mock_notification(
            recipient=locked_order.courier,
            channel=NotificationLog.Channel.SMS_MOCK,
            message=(
                f'Аренда #{locked_order.id} ({locked_scooter.inventory_code}) завершена '
                f'{return_date:%d.%m.%Y}. Итого за аренду: {locked_order.final_total} ₽.'
                f'{overdue_note}'
            ),
        )

    return locked_order


def cancel_rental_order(order: RentalOrder, actor) -> RentalOrder:
    """Отменяет неполученную бронь и возвращает самокат в доступный статус."""
    with transaction.atomic():
        locked_order = RentalOrder.objects.select_for_update().select_related(
            'scooter', 'courier'
        ).get(pk=order.pk)
        locked_scooter = Scooter.objects.select_for_update().get(pk=locked_order.scooter_id)

        if locked_order.status != RentalOrder.Status.RESERVED:
            raise ValidationError('Отменить можно только заказ в статусе «Забронирован».')

        locked_order.status = RentalOrder.Status.CANCELLED
        locked_order.payment_mock_status = RentalOrder.PaymentMockStatus.REFUNDED_MOCK
        locked_order.save(update_fields=['status', 'payment_mock_status'])

        has_open_ticket = MaintenanceTicket.objects.filter(
            scooter=locked_scooter,
            status__in=[MaintenanceTicket.Status.NEW, MaintenanceTicket.Status.IN_PROGRESS],
        ).exists()
        locked_scooter.status = (
            Scooter.Status.MAINTENANCE if has_open_ticket else Scooter.Status.AVAILABLE
        )
        locked_scooter.save(update_fields=['status'])

        send_mock_notification(
            recipient=locked_order.courier,
            channel=NotificationLog.Channel.SMS_MOCK,
            message=(
                f'Бронь #{locked_order.id} ({locked_scooter.inventory_code}) отменена '
                f'пользователем {actor.username}. Выполнен возврат средств (заглушка).'
            ),
        )

    return locked_order


def create_maintenance_ticket(
    scooter: Scooter,
    reporter,
    issue_type: str = MaintenanceTicket.IssueType.OTHER,
    description: str = '',
    related_order: RentalOrder | None = None,
) -> MaintenanceTicket:
    """Создаёт заявку на ТО/ремонт и переводит самокат в статус «На ТО»."""
    clean_description = (description or '').strip()
    if not clean_description:
        raise ValidationError('Опишите неисправность или причину постановки на ТО.')

    with transaction.atomic():
        locked_scooter = Scooter.objects.select_for_update().get(pk=scooter.pk)
        if locked_scooter.status == Scooter.Status.RETIRED:
            raise ValidationError('Нельзя создать заявку ТО для списанного самоката.')

        ticket = MaintenanceTicket.objects.create(
            scooter=locked_scooter,
            related_order=related_order,
            reporter=reporter,
            issue_type=issue_type,
            description=clean_description,
            status=MaintenanceTicket.Status.NEW,
        )

        locked_scooter.status = Scooter.Status.MAINTENANCE
        locked_scooter.save(update_fields=['status'])

        send_mock_notification(
            recipient=reporter,
            channel=NotificationLog.Channel.TG_MOCK,
            message=(
                f'Заявка ТО #{ticket.id} по самокату {locked_scooter.inventory_code} '
                f'({ticket.get_issue_type_display()}) создана и передана механику.'
            ),
        )

    return ticket


def take_ticket(ticket: MaintenanceTicket, mechanic) -> MaintenanceTicket:
    """Назначает заявку ТО механику и переводит её в статус «В работе»."""
    with transaction.atomic():
        locked_ticket = MaintenanceTicket.objects.select_for_update().select_related(
            'scooter'
        ).get(pk=ticket.pk)
        locked_scooter = Scooter.objects.select_for_update().get(pk=locked_ticket.scooter_id)

        if locked_ticket.status != MaintenanceTicket.Status.NEW:
            raise ValidationError('Взять в работу можно только заявку в статусе «Новая».')

        locked_ticket.mechanic = mechanic
        locked_ticket.status = MaintenanceTicket.Status.IN_PROGRESS
        locked_ticket.save(update_fields=['mechanic', 'status'])

        if locked_scooter.status != Scooter.Status.MAINTENANCE:
            locked_scooter.status = Scooter.Status.MAINTENANCE
            locked_scooter.save(update_fields=['status'])

    return locked_ticket


def complete_ticket(
    ticket: MaintenanceTicket,
    mechanic,
    resolution_notes: str = '',
    battery_pct: int = 100,
) -> MaintenanceTicket:
    """Завершает заявку ТО, обнуляет пробег до ТО, обновляет заряд и возвращает самокат в строй."""
    try:
        target_battery = int(battery_pct)
    except (TypeError, ValueError) as exc:
        raise ValidationError('Уровень заряда АКБ должен быть целым числом от 0 до 100.') from exc

    if not (0 <= target_battery <= 100):
        raise ValidationError('Уровень заряда АКБ должен быть в диапазоне от 0 до 100%.')

    with transaction.atomic():
        locked_ticket = MaintenanceTicket.objects.select_for_update().select_related(
            'scooter', 'reporter'
        ).get(pk=ticket.pk)
        locked_scooter = Scooter.objects.select_for_update().get(pk=locked_ticket.scooter_id)

        if locked_ticket.status == MaintenanceTicket.Status.DONE:
            raise ValidationError('Эта заявка ТО уже завершена.')

        if locked_ticket.mechanic is None:
            locked_ticket.mechanic = mechanic
        locked_ticket.resolution_notes = (resolution_notes or '').strip() or 'ТО выполнено, узлы проверены.'
        locked_ticket.status = MaintenanceTicket.Status.DONE
        locked_ticket.closed_at = timezone.now()
        locked_ticket.save(update_fields=['mechanic', 'resolution_notes', 'status', 'closed_at'])

        locked_scooter.km_since_service = 0
        locked_scooter.battery_pct = target_battery

        has_other_open_ticket = (
            MaintenanceTicket.objects.filter(
                scooter=locked_scooter,
                status__in=[MaintenanceTicket.Status.NEW, MaintenanceTicket.Status.IN_PROGRESS],
            )
            .exclude(pk=locked_ticket.pk)
            .exists()
        )
        has_active_order = RentalOrder.objects.filter(
            scooter=locked_scooter,
            status__in=[RentalOrder.Status.RESERVED, RentalOrder.Status.ACTIVE],
        ).exists()

        if not has_other_open_ticket and not has_active_order:
            locked_scooter.status = Scooter.Status.AVAILABLE

        locked_scooter.save(update_fields=['km_since_service', 'battery_pct', 'status'])

        send_mock_notification(
            recipient=locked_ticket.reporter,
            channel=NotificationLog.Channel.TG_MOCK,
            message=(
                f'ТО по заявке #{locked_ticket.id} ({locked_scooter.inventory_code}) завершено '
                f'механиком {mechanic.username}. Заряд АКБ: {target_battery}%, '
                f'статус самоката: «{locked_scooter.get_status_display()}».'
            ),
        )

    return locked_ticket


def simulate_telemetry_update(
    scooter: Scooter,
    actor,
    battery_pct: int,
    add_km: int = 0,
) -> tuple[Scooter, bool]:
    """Имитирует получение пакета IoT-телеметрии от самоката и срабатывание порога ТО."""
    # TODO(team): подключить приём реальных пакетов телеметрии через MQTT/HTTP-вебхук вместо ручного симулятора
    try:
        new_battery = int(battery_pct)
        delta_km = int(add_km)
    except (TypeError, ValueError) as exc:
        raise ValidationError('Заряд АКБ и добавленный пробег должны быть целыми числами.') from exc

    if not (0 <= new_battery <= 100):
        raise ValidationError('Заряд АКБ должен быть в диапазоне от 0 до 100%.')
    if delta_km < 0:
        raise ValidationError('Добавляемый пробег не может быть отрицательным.')

    maintenance_triggered = False

    with transaction.atomic():
        locked_scooter = Scooter.objects.select_for_update().get(pk=scooter.pk)
        locked_scooter.battery_pct = new_battery
        locked_scooter.mileage_km += delta_km
        locked_scooter.km_since_service += delta_km

        threshold_reached = (
            locked_scooter.km_since_service >= locked_scooter.service_interval_km
            or locked_scooter.battery_pct < LOW_BATTERY_THRESHOLD_PCT
        )

        if threshold_reached:
            maintenance_triggered = True
            has_open_ticket = MaintenanceTicket.objects.filter(
                scooter=locked_scooter,
                status__in=[MaintenanceTicket.Status.NEW, MaintenanceTicket.Status.IN_PROGRESS],
            ).exists()

            if locked_scooter.status == Scooter.Status.AVAILABLE:
                locked_scooter.status = Scooter.Status.MAINTENANCE

            if not has_open_ticket and locked_scooter.status != Scooter.Status.RETIRED:
                reason = (
                    f'IoT-симулятор: достигнут порог пробега '
                    f'{locked_scooter.km_since_service}/{locked_scooter.service_interval_km} км'
                    if locked_scooter.km_since_service >= locked_scooter.service_interval_km
                    else f'IoT-симулятор: критический заряд АКБ {locked_scooter.battery_pct}%'
                )
                issue_type = (
                    MaintenanceTicket.IssueType.SCHEDULED_TO
                    if locked_scooter.km_since_service >= locked_scooter.service_interval_km
                    else MaintenanceTicket.IssueType.BATTERY
                )
                MaintenanceTicket.objects.create(
                    scooter=locked_scooter,
                    reporter=actor,
                    issue_type=issue_type,
                    description=reason,
                    status=MaintenanceTicket.Status.NEW,
                )

            send_mock_notification(
                recipient=actor,
                channel=NotificationLog.Channel.TG_MOCK,
                message=(
                    f'[IoT-Алерт] Самокат {locked_scooter.inventory_code}: '
                    f'АКБ {locked_scooter.battery_pct}%, пробег с ТО '
                    f'{locked_scooter.km_since_service}/{locked_scooter.service_interval_km} км. '
                    f'Требуется ТО!'
                ),
            )

        locked_scooter.save(
            update_fields=['battery_pct', 'mileage_km', 'km_since_service', 'status']
        )

    return locked_scooter, maintenance_triggered
