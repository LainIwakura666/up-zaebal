"""Тесты статусной машины аренды, 152-ФЗ, блокировки двойной брони, ТО и IoT-заглушки."""

from datetime import date

import pytest
from django.core.exceptions import ValidationError

from fleet.models import (
    MaintenanceTicket,
    NotificationLog,
    RentalOrder,
    Scooter,
    UserProfile,
)
from fleet.services import (
    cancel_rental_order,
    complete_ticket,
    create_maintenance_ticket,
    create_rental_order,
    issue_scooter,
    return_scooter,
    simulate_telemetry_update,
    take_ticket,
)


@pytest.mark.django_db
def test_pdn_consent_required_before_creating_order(demo_users, scooter, tariffs):
    """Заказ не создаётся без подтверждения согласия 152-ФЗ."""
    courier = demo_users[UserProfile.Role.COURIER]
    with pytest.raises(ValidationError, match='152-ФЗ'):
        create_rental_order(
            courier=courier,
            scooter=scooter,
            tariff=tariffs['shift'],
            pdn_consent_accepted=False,
        )

    scooter.refresh_from_db()
    assert RentalOrder.objects.count() == 0
    assert scooter.status == Scooter.Status.AVAILABLE


@pytest.mark.django_db
def test_double_booking_is_prevented(demo_users, scooter, tariffs):
    """Повторное бронирование уже забронированного самоката запрещено."""
    courier = demo_users[UserProfile.Role.COURIER]

    order = create_rental_order(
        courier=courier,
        scooter=scooter,
        tariff=tariffs['shift'],
        pdn_consent_accepted=True,
    )
    scooter.refresh_from_db()
    assert order.status == RentalOrder.Status.RESERVED
    assert order.payment_mock_status == RentalOrder.PaymentMockStatus.PAID_MOCK
    assert scooter.status == Scooter.Status.RESERVED
    assert NotificationLog.objects.filter(recipient=courier).exists()

    with pytest.raises(ValidationError, match='недоступен'):
        create_rental_order(
            courier=courier,
            scooter=scooter,
            tariff=tariffs['shift'],
            pdn_consent_accepted=True,
        )
    assert RentalOrder.objects.count() == 1


@pytest.mark.django_db
def test_issue_return_and_maintenance_triggers(demo_users, scooter, tariffs):
    """Проверяет переходы бронь -> выдача -> возврат на ТО (износ / разряд / флаг)."""
    courier = demo_users[UserProfile.Role.COURIER]
    dispatcher = demo_users[UserProfile.Role.DISPATCHER]

    order = create_rental_order(
        courier=courier,
        scooter=scooter,
        tariff=tariffs['shift'],
        start_date=date(2026, 12, 5),
        pdn_consent_accepted=True,
    )

    # Нельзя вернуть невыданный заказ
    with pytest.raises(ValidationError):
        return_scooter(order=order, actual_end_date=date(2026, 12, 6), dispatcher=dispatcher)

    issued = issue_scooter(order=order, dispatcher=dispatcher)
    scooter.refresh_from_db()
    assert issued.status == RentalOrder.Status.ACTIVE
    assert scooter.status == Scooter.Status.RENTED

    # Нельзя повторно выдать активный заказ
    with pytest.raises(ValidationError):
        issue_scooter(order=issued, dispatcher=dispatcher)

    # Возврат с разрядом АКБ ниже 20% должен перевести самокат на ТО и открыть заявку
    returned = return_scooter(
        order=issued,
        actual_end_date=date(2026, 12, 6),
        dispatcher=dispatcher,
        battery_pct=15,
        trip_km=40,
    )
    scooter.refresh_from_db()
    assert returned.status == RentalOrder.Status.RETURNED
    assert scooter.status == Scooter.Status.MAINTENANCE
    assert scooter.km_since_service == 140
    assert MaintenanceTicket.objects.filter(
        scooter=scooter,
        status=MaintenanceTicket.Status.NEW,
    ).exists()


@pytest.mark.django_db
def test_cancel_reserved_order_returns_scooter_to_available(demo_users, scooter, tariffs):
    """Отмена неполученной брони возвращает самокат в «Доступен» и помечает возврат средств."""
    courier = demo_users[UserProfile.Role.COURIER]
    order = create_rental_order(
        courier=courier,
        scooter=scooter,
        tariff=tariffs['shift'],
        pdn_consent_accepted=True,
    )

    cancelled = cancel_rental_order(order=order, actor=courier)
    scooter.refresh_from_db()
    assert cancelled.status == RentalOrder.Status.CANCELLED
    assert cancelled.payment_mock_status == RentalOrder.PaymentMockStatus.REFUNDED_MOCK
    assert scooter.status == Scooter.Status.AVAILABLE


@pytest.mark.django_db
def test_maintenance_ticket_lifecycle_resets_service_km(demo_users, scooter):
    """Проверяет полный жизненный цикл заявки ТО: создание -> в работу -> завершение -> доступен."""
    dispatcher = demo_users[UserProfile.Role.DISPATCHER]
    mechanic = demo_users[UserProfile.Role.MECHANIC]

    scooter.km_since_service = 520
    scooter.battery_pct = 18
    scooter.save()

    ticket = create_maintenance_ticket(
        scooter=scooter,
        reporter=dispatcher,
        issue_type=MaintenanceTicket.IssueType.SCHEDULED_TO,
        description='Превышен пробег до ТО.',
    )
    scooter.refresh_from_db()
    assert ticket.status == MaintenanceTicket.Status.NEW
    assert scooter.status == Scooter.Status.MAINTENANCE

    in_progress = take_ticket(ticket=ticket, mechanic=mechanic)
    assert in_progress.status == MaintenanceTicket.Status.IN_PROGRESS
    assert in_progress.mechanic == mechanic

    with pytest.raises(ValidationError):
        take_ticket(ticket=in_progress, mechanic=mechanic)

    done = complete_ticket(
        ticket=in_progress,
        mechanic=mechanic,
        resolution_notes='Замена колодок, зарядка до 100%.',
        battery_pct=100,
    )
    scooter.refresh_from_db()
    assert done.status == MaintenanceTicket.Status.DONE
    assert done.closed_at is not None
    assert scooter.km_since_service == 0
    assert scooter.battery_pct == 100
    assert scooter.status == Scooter.Status.AVAILABLE


@pytest.mark.django_db
def test_telemetry_simulator_triggers_maintenance_threshold(demo_users, scooter):
    """Симулятор телеметрии переводит доступный самокат на ТО при превышении порога."""
    mechanic = demo_users[UserProfile.Role.MECHANIC]

    updated, triggered = simulate_telemetry_update(
        scooter=scooter,
        actor=mechanic,
        battery_pct=55,
        add_km=420,
    )
    assert triggered is True
    assert updated.km_since_service == 520
    assert updated.status == Scooter.Status.MAINTENANCE
    assert MaintenanceTicket.objects.filter(
        scooter=updated,
        status=MaintenanceTicket.Status.NEW,
    ).exists()
    assert NotificationLog.objects.filter(
        recipient=mechanic,
        channel=NotificationLog.Channel.TG_MOCK,
    ).exists()
