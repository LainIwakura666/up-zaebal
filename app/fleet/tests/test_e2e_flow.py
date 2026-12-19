"""Сквозной E2E-тест пользовательских сценариев (Курьер -> Диспетчер -> Механик -> Доступен) и RBAC."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from fleet.models import (
    MaintenanceTicket,
    NotificationLog,
    RentalOrder,
    Scooter,
    Tariff,
)


@pytest.mark.django_db
def test_seed_demo_is_idempotent():
    """Команда seed_demo идемпотентна при повторном вызове."""
    call_command('seed_demo', '--reset')
    first_counts = (
        Scooter.objects.count(),
        Tariff.objects.count(),
        RentalOrder.objects.count(),
        MaintenanceTicket.objects.count(),
    )
    assert first_counts == (12, 3, 6, 3)

    call_command('seed_demo')
    second_counts = (
        Scooter.objects.count(),
        Tariff.objects.count(),
        RentalOrder.objects.count(),
        MaintenanceTicket.objects.count(),
    )
    assert second_counts == first_counts


@pytest.mark.django_db
def test_full_e2e_courier_dispatcher_mechanic_flow(client, demo_users, scooter, tariffs, addons):
    """Сквозной E2E-тест по ролям через HTTP views + проверка RBAC и серверной цены."""
    # 1. Главная и каталог доступны гостю, кабинет курьера требует входа
    home_resp = client.get(reverse('fleet:home'))
    assert home_resp.status_code == 200
    assert 'ScootFleet' in home_resp.content.decode()

    unauth_courier = client.get(reverse('fleet:courier'))
    assert unauth_courier.status_code == 302
    assert '/login/' in unauth_courier['Location']

    # 2. Быстрый демо-вход как Курьер
    login_resp = client.post(
        reverse('fleet:demo_login'),
        {'username': 'courier1'},
        follow=True,
    )
    assert login_resp.status_code == 200
    assert login_resp.wsgi_request.user.username == 'courier1'

    # 3. RBAC: курьер не может зайти в кабинеты Диспетчера и Механика
    assert client.get(reverse('fleet:dispatcher')).status_code == 403
    assert client.get(reverse('fleet:mechanic')).status_code == 403

    # 4. Каталог с фильтрами
    cat_resp = client.get(
        reverse('fleet:catalog'),
        {'hub': scooter.hub_id, 'min_battery': '80', 'status': 'available'},
    )
    assert cat_resp.status_code == 200
    assert scooter.inventory_code in cat_resp.content.decode()

    # 5. Попытка аренды БЕЗ согласия 152-ФЗ должна отклоняться
    today = timezone.localdate()
    rent_url = reverse('fleet:rent_scooter', args=[scooter.id])
    bad_rent_resp = client.post(
        rent_url,
        {
            'tariff': tariffs['shift'].id,
            'units': '1',
            'start_date': today.isoformat(),
            'addons': [addons['battery'].id],
            'payment_confirmed': 'on',
        },
    )
    assert bad_rent_resp.status_code == 200
    assert '152-ФЗ' in bad_rent_resp.content.decode()
    assert RentalOrder.objects.count() == 0

    # 6. Оформление аренды с согласием 152-ФЗ + попыткой подмены цены в POST
    good_rent_resp = client.post(
        rent_url,
        {
            'tariff': tariffs['shift'].id,
            'units': '2',
            'start_date': today.isoformat(),
            'addons': [addons['battery'].id, addons['helmet'].id],
            'pdn_consent_accepted': 'on',
            'payment_confirmed': 'on',
            'final_total': '1.00',  # Должно игнорироваться сервером
        },
        follow=True,
    )
    assert good_rent_resp.status_code == 200

    order = RentalOrder.objects.get()
    scooter.refresh_from_db()
    assert order.status == RentalOrder.Status.RESERVED
    assert order.payment_mock_status == RentalOrder.PaymentMockStatus.PAID_MOCK
    assert order.pdn_consent_accepted is True
    # 2 * 600 + (450 + 150) = 1800.00
    assert order.final_total == Decimal('1800.00')
    assert scooter.status == Scooter.Status.RESERVED
    assert 'ЭЛЕКТРОННЫЙ ЧЕК (ЗАГЛУШКА)' in good_rent_resp.content.decode()

    # 7. Повторное бронирование того же самоката через HTTP запрещено
    dup_resp = client.post(
        rent_url,
        {
            'tariff': tariffs['shift'].id,
            'units': '1',
            'start_date': today.isoformat(),
            'pdn_consent_accepted': 'on',
            'payment_confirmed': 'on',
        },
    )
    assert dup_resp.status_code == 200
    assert RentalOrder.objects.count() == 1

    # 8. Быстрый демо-вход как Диспетчер и выдача самоката
    client.post(reverse('fleet:demo_login'), {'username': 'dispatcher1'})
    disp_resp = client.get(reverse('fleet:dispatcher'))
    assert disp_resp.status_code == 200

    issue_resp = client.post(
        reverse('fleet:dispatcher_issue_order', args=[order.id]),
        follow=True,
    )
    assert issue_resp.status_code == 200
    order.refresh_from_db()
    scooter.refresh_from_db()
    assert order.status == RentalOrder.Status.ACTIVE
    assert scooter.status == Scooter.Status.RENTED

    # 9. Курьер подаёт заявку о поломке / ТО по текущей аренде, затем диспетчер принимает возврат с просрочкой 1 день
    client.post(reverse('fleet:demo_login'), {'username': 'courier1'})
    report_resp = client.post(
        reverse('fleet:courier_report_issue', args=[order.id]),
        {
            'issue_type': MaintenanceTicket.IssueType.BRAKES,
            'description': 'Скрип и ослабление заднего тормоза.',
        },
        follow=True,
    )
    assert report_resp.status_code == 200
    ticket = MaintenanceTicket.objects.get(scooter=scooter)
    assert ticket.status == MaintenanceTicket.Status.NEW

    client.post(reverse('fleet:demo_login'), {'username': 'dispatcher1'})
    late_date = order.planned_end_date + timedelta(days=1)
    return_resp = client.post(
        reverse('fleet:dispatcher_return_order', args=[order.id]),
        {
            'actual_end_date': late_date.isoformat(),
            'send_to_maintenance': 'on',
            'trip_km': '55',
            'battery_pct': '40',
        },
        follow=True,
    )
    assert return_resp.status_code == 200
    order.refresh_from_db()
    scooter.refresh_from_db()
    assert order.status == RentalOrder.Status.RETURNED
    assert order.overdue_fee == Decimal('800.00')
    assert order.final_total == Decimal('2600.00')
    assert scooter.status == Scooter.Status.MAINTENANCE
    assert scooter.km_since_service == 155

    # 10. Быстрый демо-вход как Механик -> взять тикет -> завершить ТО -> самокат снова «Доступен»
    client.post(reverse('fleet:demo_login'), {'username': 'mechanic1'})
    mech_resp = client.get(reverse('fleet:mechanic'))
    assert mech_resp.status_code == 200
    assert scooter.inventory_code in mech_resp.content.decode()

    client.post(reverse('fleet:mechanic_take_ticket', args=[ticket.id]), follow=True)
    ticket.refresh_from_db()
    assert ticket.status == MaintenanceTicket.Status.IN_PROGRESS

    client.post(
        reverse('fleet:mechanic_complete_ticket', args=[ticket.id]),
        {'battery_pct': '100', 'resolution_notes': 'Тормоза отрегулированы, АКБ заряжен.'},
        follow=True,
    )
    ticket.refresh_from_db()
    scooter.refresh_from_db()
    assert ticket.status == MaintenanceTicket.Status.DONE
    assert scooter.km_since_service == 0
    assert scooter.battery_pct == 100
    assert scooter.status == Scooter.Status.AVAILABLE

    # 11. Самокат снова отображается в доступных в каталоге
    cat_after = client.get(reverse('fleet:catalog'), {'status': 'available'})
    assert scooter.inventory_code in cat_after.content.decode()

    # 12. Симулятор IoT, Аналитика (с TODO-меткой) и Django Admin под admin1
    client.post(reverse('fleet:demo_login'), {'username': 'admin1'})
    sim_resp = client.get(reverse('fleet:telemetry_sim'))
    assert sim_resp.status_code == 200

    analytics_resp = client.get(reverse('fleet:analytics'))
    assert analytics_resp.status_code == 200
    assert 'TODO для команды' in analytics_resp.content.decode()

    admin_resp = client.get('/admin/')
    assert admin_resp.status_code == 200
    assert NotificationLog.objects.count() >= 4


@pytest.mark.django_db
def test_password_login_prefilled_rent_date_and_telemetry_http(client, demo_users, scooter, tariffs):
    """Проверяет обычный вход по паролю, предзаполнение даты на /rent/ и POST на /telemetry-sim/."""
    login_resp = client.post(
        reverse('fleet:login'),
        {'username': 'courier1', 'password': 'demo1234'},
        follow=True,
    )
    assert login_resp.status_code == 200
    assert login_resp.wsgi_request.user.username == 'courier1'

    rent_get = client.get(reverse('fleet:rent_scooter', args=[scooter.id]))
    assert rent_get.status_code == 200
    today_iso = timezone.localdate().isoformat()
    assert f'value="{today_iso}"' in rent_get.content.decode()

    sim_post = client.post(
        reverse('fleet:telemetry_sim'),
        {'scooter': scooter.id, 'battery_pct': '12', 'add_km': '450'},
        follow=True,
    )
    assert sim_post.status_code == 200
    scooter.refresh_from_db()
    assert scooter.status == Scooter.Status.MAINTENANCE
    assert scooter.battery_pct == 12
    assert scooter.km_since_service == 550

