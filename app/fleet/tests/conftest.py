"""Общие pytest-фикстуры для модульных и E2E-тестов ScootFleet."""

from decimal import Decimal

import pytest
from django.contrib.auth.models import User

from fleet.models import AddonOption, Hub, Scooter, Tariff, UserProfile


@pytest.fixture
def demo_users(db):
    """Создаёт пользователей для всех 4 ролей."""
    specs = [
        ('courier1', UserProfile.Role.COURIER, 'CUR-104', False),
        ('dispatcher1', UserProfile.Role.DISPATCHER, '', False),
        ('mechanic1', UserProfile.Role.MECHANIC, '', False),
        ('admin1', UserProfile.Role.ADMIN, '', True),
    ]
    users = {}
    for username, role, badge, is_admin in specs:
        user = User.objects.create_user(
            username=username,
            password='demo1234',
            is_staff=is_admin,
            is_superuser=is_admin,
        )
        UserProfile.objects.create(
            user=user,
            role=role,
            phone='+7 (999) 000-00-00',
            courier_badge_id=badge,
        )
        users[role] = user
    return users


@pytest.fixture
def hub(db):
    """Создаёт тестовый хаб."""
    return Hub.objects.create(
        name='Хаб «Центральный»',
        address='ул. Тверская, д. 12',
        capacity_slots=20,
    )


@pytest.fixture
def tariffs(db):
    """Создаёт три базовых тарифа (смена, неделя, месяц)."""
    return {
        'shift': Tariff.objects.create(
            name='Смена (1 день)',
            period_type=Tariff.PeriodType.SHIFT,
            duration_days=1,
            base_price=Decimal('600.00'),
            overdue_daily_fee=Decimal('800.00'),
            deposit_amount=Decimal('2000.00'),
        ),
        'week': Tariff.objects.create(
            name='Неделя (7 дней)',
            period_type=Tariff.PeriodType.WEEK,
            duration_days=7,
            base_price=Decimal('3200.00'),
            overdue_daily_fee=Decimal('650.00'),
            deposit_amount=Decimal('2000.00'),
        ),
        'month': Tariff.objects.create(
            name='Месяц (30 дней)',
            period_type=Tariff.PeriodType.MONTH,
            duration_days=30,
            base_price=Decimal('9900.00'),
            overdue_daily_fee=Decimal('500.00'),
            deposit_amount=Decimal('2000.00'),
        ),
    }


@pytest.fixture
def addons(db):
    """Создаёт набор дополнительных опций."""
    return {
        'battery': AddonOption.objects.create(name='Запасной АКБ', price=Decimal('450.00')),
        'helmet': AddonOption.objects.create(name='Шлем защитный', price=Decimal('150.00')),
        'bag': AddonOption.objects.create(name='Термокороб курьера', price=Decimal('300.00')),
    }


@pytest.fixture
def scooter(hub):
    """Создаёт доступный электросамокат."""
    return Scooter.objects.create(
        inventory_code='SF-T01',
        model_name='Ninebot Max Pro',
        hub=hub,
        status=Scooter.Status.AVAILABLE,
        battery_pct=90,
        mileage_km=300,
        km_since_service=100,
        service_interval_km=500,
    )
