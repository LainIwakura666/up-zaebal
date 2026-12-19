"""Модульные тесты расчёта стоимости тарифов, опций, залога и штрафов за просрочку."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from fleet.models import UserProfile
from fleet.services import (
    calculate_rental_quote,
    create_rental_order,
    issue_scooter,
    return_scooter,
)


@pytest.mark.django_db
def test_calculate_quote_single_and_multi_unit_tariffs(tariffs, addons):
    """Проверяет расчёт базовой стоимости, опций и залога для разных тарифов."""
    quote_shift = calculate_rental_quote(
        tariff=tariffs['shift'],
        days_or_units=3,
        addons=[addons['battery'], addons['helmet']],
    )
    assert quote_shift.base_total == Decimal('1800.00')
    assert quote_shift.addons_total == Decimal('600.00')
    assert quote_shift.deposit_amount == Decimal('2000.00')
    assert quote_shift.total == Decimal('2400.00')
    assert quote_shift.total_with_deposit == Decimal('4400.00')
    assert quote_shift.duration_days == 3

    quote_week = calculate_rental_quote(tariff=tariffs['week'], days_or_units=2)
    assert quote_week.base_total == Decimal('6400.00')
    assert quote_week.addons_total == Decimal('0.00')
    assert quote_week.total == Decimal('6400.00')
    assert quote_week.duration_days == 14

    quote_month = calculate_rental_quote(
        tariff=tariffs['month'],
        days_or_units=1,
        addons=[addons['bag']],
    )
    assert quote_month.base_total == Decimal('9900.00')
    assert quote_month.addons_total == Decimal('300.00')
    assert quote_month.total == Decimal('10200.00')
    assert quote_month.duration_days == 30


@pytest.mark.django_db
@pytest.mark.parametrize('invalid_units', [0, -1, 'invalid'])
def test_calculate_quote_rejects_invalid_units(tariffs, invalid_units):
    """Проверяет валидацию некорректного числа периодов аренды."""
    with pytest.raises(ValidationError):
        calculate_rental_quote(tariff=tariffs['shift'], days_or_units=invalid_units)


@pytest.mark.django_db
def test_overdue_fee_math_on_return(demo_users, scooter, tariffs, addons):
    """Проверяет расчёт просрочки при возврате в срок и с опозданием на 3 дня."""
    courier = demo_users[UserProfile.Role.COURIER]
    dispatcher = demo_users[UserProfile.Role.DISPATCHER]
    start = date(2026, 12, 1)

    order = create_rental_order(
        courier=courier,
        scooter=scooter,
        tariff=tariffs['shift'],
        addons=[addons['helmet']],
        start_date=start,
        units=2,
        pdn_consent_accepted=True,
    )
    assert order.planned_end_date == date(2026, 12, 3)
    assert order.final_total == Decimal('1350.00')

    issue_scooter(order=order, dispatcher=dispatcher)

    # Возврат с просрочкой на 3 дня (3 * 800 = 2400 ₽)
    returned = return_scooter(
        order=order,
        actual_end_date=order.planned_end_date + timedelta(days=3),
        dispatcher=dispatcher,
    )
    assert returned.overdue_fee == Decimal('2400.00')
    assert returned.final_total == Decimal('3750.00')


@pytest.mark.django_db
def test_on_time_and_early_return_has_zero_overdue(demo_users, scooter, tariffs):
    """Проверяет отсутствие штрафа при возврате в срок или раньше срока."""
    courier = demo_users[UserProfile.Role.COURIER]
    dispatcher = demo_users[UserProfile.Role.DISPATCHER]
    start = date(2026, 12, 10)

    order = create_rental_order(
        courier=courier,
        scooter=scooter,
        tariff=tariffs['week'],
        start_date=start,
        units=1,
        pdn_consent_accepted=True,
    )
    issue_scooter(order=order, dispatcher=dispatcher)

    returned = return_scooter(
        order=order,
        actual_end_date=order.planned_end_date - timedelta(days=1),
        dispatcher=dispatcher,
    )
    assert returned.overdue_fee == Decimal('0.00')
    assert returned.final_total == Decimal('3200.00')
