"""Команда наполнения базы данных демонстрационными данными ScootFleet."""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from fleet.models import (
    AddonOption,
    Hub,
    MaintenanceTicket,
    NotificationLog,
    RentalOrder,
    Scooter,
    Tariff,
    UserProfile,
)


class Command(BaseCommand):
    """Идемпотентный сидер демо-данных парка ScootFleet."""

    help = 'Наполняет БД демо-данными (хабы, самокаты, тарифы, опции, роли, заказы и заявки ТО).'

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            '--reset',
            action='store_true',
            help='Полностью очистить демонстрационные данные перед повторным заполнением.',
        )

    @transaction.atomic
    def handle(self, *args, **options) -> None:
        if options.get('reset'):
            self.stdout.write('Очистка текущих демо-данных...')
            NotificationLog.objects.all().delete()
            MaintenanceTicket.objects.all().delete()
            RentalOrder.objects.all().delete()
            Scooter.objects.all().delete()
            AddonOption.objects.all().delete()
            Tariff.objects.all().delete()
            Hub.objects.all().delete()
            User.objects.filter(
                username__in=['courier1', 'dispatcher1', 'mechanic1', 'admin1']
            ).delete()

        # 1. Демо-пользователи и профили ролей
        users_spec = [
            {
                'username': 'courier1',
                'first_name': 'Алексей',
                'last_name': 'Соколов',
                'email': 'courier1@scootfleet.local',
                'role': UserProfile.Role.COURIER,
                'phone': '+7 (999) 111-22-33',
                'courier_badge_id': 'CUR-104',
                'is_staff': False,
                'is_superuser': False,
            },
            {
                'username': 'dispatcher1',
                'first_name': 'Мария',
                'last_name': 'Волкова',
                'email': 'dispatcher1@scootfleet.local',
                'role': UserProfile.Role.DISPATCHER,
                'phone': '+7 (999) 222-33-44',
                'courier_badge_id': '',
                'is_staff': False,
                'is_superuser': False,
            },
            {
                'username': 'mechanic1',
                'first_name': 'Дмитрий',
                'last_name': 'Кузнецов',
                'email': 'mechanic1@scootfleet.local',
                'role': UserProfile.Role.MECHANIC,
                'phone': '+7 (999) 333-44-55',
                'courier_badge_id': '',
                'is_staff': False,
                'is_superuser': False,
            },
            {
                'username': 'admin1',
                'first_name': 'Ольга',
                'last_name': 'Новикова',
                'email': 'admin1@scootfleet.local',
                'role': UserProfile.Role.ADMIN,
                'phone': '+7 (999) 444-55-66',
                'courier_badge_id': '',
                'is_staff': True,
                'is_superuser': True,
            },
        ]

        users_by_name = {}
        for spec in users_spec:
            user, created = User.objects.get_or_create(
                username=spec['username'],
                defaults={
                    'first_name': spec['first_name'],
                    'last_name': spec['last_name'],
                    'email': spec['email'],
                    'is_staff': spec['is_staff'],
                    'is_superuser': spec['is_superuser'],
                },
            )
            if created:
                user.set_password('demo1234')
                user.save()
            UserProfile.objects.get_or_create(
                user=user,
                defaults={
                    'role': spec['role'],
                    'phone': spec['phone'],
                    'courier_badge_id': spec['courier_badge_id'],
                },
            )
            users_by_name[spec['username']] = user

        # 2. Хабы (3 шт.)
        hubs_spec = [
            ('Хаб «Центральный»', 'ул. Тверская, д. 12', 25),
            ('Хаб «Южный»', 'ул. Профсоюзная, д. 45', 20),
            ('Хаб «Восточный»', 'ш. Энтузиастов, д. 31', 18),
        ]
        hubs = {}
        for name, address, slots in hubs_spec:
            hub, _ = Hub.objects.get_or_create(
                name=name,
                defaults={'address': address, 'capacity_slots': slots},
            )
            hubs[name] = hub

        # 3. Тарифы (3 шт.)
        tariffs_spec = [
            ('Смена (1 день)', Tariff.PeriodType.SHIFT, 1, Decimal('600.00'), Decimal('800.00'), Decimal('2000.00')),
            ('Неделя (7 дней)', Tariff.PeriodType.WEEK, 7, Decimal('3200.00'), Decimal('650.00'), Decimal('2000.00')),
            ('Месяц (30 дней)', Tariff.PeriodType.MONTH, 30, Decimal('9900.00'), Decimal('500.00'), Decimal('2000.00')),
        ]
        tariffs = {}
        for name, p_type, days, base_price, overdue_fee, deposit in tariffs_spec:
            tariff, _ = Tariff.objects.get_or_create(
                name=name,
                defaults={
                    'period_type': p_type,
                    'duration_days': days,
                    'base_price': base_price,
                    'overdue_daily_fee': overdue_fee,
                    'deposit_amount': deposit,
                },
            )
            tariffs[p_type] = tariff

        # 4. Дополнительные опции (4 шт.)
        addons_spec = [
            ('Запасной АКБ', Decimal('450.00'), 'Съёмный сменный аккумулятор для продления пробега на 45 км.'),
            ('Шлем защитный', Decimal('150.00'), 'Лёгкий вентилируемый городской шлем.'),
            ('Термокороб курьера', Decimal('300.00'), 'Усиленный терморюкзак с креплением на рулевую стойку.'),
            ('Держатель телефона', Decimal('100.00'), 'Антивибрационный металлический держатель на руль.'),
        ]
        addons = {}
        for name, price, desc in addons_spec:
            addon, _ = AddonOption.objects.get_or_create(
                name=name,
                defaults={'price': price, 'description': desc},
            )
            addons[name] = addon

        # 5. Электросамокаты (12 шт. в разных статусах)
        hub_c = hubs['Хаб «Центральный»']
        hub_s = hubs['Хаб «Южный»']
        hub_e = hubs['Хаб «Восточный»']

        scooters_spec = [
            ('SF-001', 'Ninebot Max Pro', hub_c, Scooter.Status.AVAILABLE, 96, 420, 120, 500),
            ('SF-002', 'Kugoo Kirin M4 Pro', hub_c, Scooter.Status.AVAILABLE, 88, 780, 280, 500),
            ('SF-003', 'Xiaomi Scooter 4 Ultra', hub_s, Scooter.Status.AVAILABLE, 92, 650, 90, 500),
            ('SF-004', 'White Siberia Nerpa', hub_s, Scooter.Status.AVAILABLE, 74, 1120, 310, 500),
            ('SF-005', 'Ninebot Max Pro', hub_e, Scooter.Status.AVAILABLE, 81, 540, 190, 500),
            ('SF-006', 'Kugoo Kirin M4 Pro', hub_e, Scooter.Status.AVAILABLE, 65, 965, 465, 500),
            ('SF-007', 'Ninebot Max Pro', hub_c, Scooter.Status.RESERVED, 90, 310, 110, 500),
            ('SF-008', 'Xiaomi Scooter 4 Ultra', hub_s, Scooter.Status.RESERVED, 85, 490, 150, 500),
            ('SF-009', 'White Siberia Nerpa', hub_c, Scooter.Status.RENTED, 68, 880, 210, 500),
            ('SF-010', 'Kugoo Kirin M4 Pro', hub_e, Scooter.Status.RENTED, 44, 1340, 390, 500),
            ('SF-011', 'Ninebot Max Pro', hub_s, Scooter.Status.MAINTENANCE, 16, 1520, 520, 500),
            ('SF-012', 'Xiaomi Scooter 4 Ultra', hub_c, Scooter.Status.MAINTENANCE, 55, 1080, 480, 500),
        ]
        scooters = {}
        for code, model_name, hub, status, battery, mileage, km_service, interval in scooters_spec:
            scooter, _ = Scooter.objects.get_or_create(
                inventory_code=code,
                defaults={
                    'model_name': model_name,
                    'hub': hub,
                    'status': status,
                    'battery_pct': battery,
                    'mileage_km': mileage,
                    'km_since_service': km_service,
                    'service_interval_km': interval,
                },
            )
            scooters[code] = scooter

        courier = users_by_name['courier1']
        dispatcher = users_by_name['dispatcher1']
        mechanic = users_by_name['mechanic1']
        today = timezone.localdate()

        # 6. Исторические, бронированные и активные заказы аренды (создаём, если база заказов пуста)
        if not RentalOrder.objects.exists():
            # Завершённый заказ в срок
            hist_ok = RentalOrder.objects.create(
                courier=courier,
                scooter=scooters['SF-001'],
                tariff=tariffs[Tariff.PeriodType.WEEK],
                units_count=1,
                start_date=today - timedelta(days=14),
                planned_end_date=today - timedelta(days=7),
                actual_end_date=today - timedelta(days=7),
                base_total=Decimal('3200.00'),
                addons_total=Decimal('400.00'),
                deposit_amount=Decimal('2000.00'),
                overdue_fee=Decimal('0.00'),
                final_total=Decimal('3600.00'),
                payment_mock_status=RentalOrder.PaymentMockStatus.PAID_MOCK,
                pdn_consent_accepted=True,
                status=RentalOrder.Status.RETURNED,
            )
            hist_ok.addons.set([addons['Термокороб курьера'], addons['Держатель телефона']])

            # Завершённый заказ с 1 днём просрочки
            hist_late = RentalOrder.objects.create(
                courier=courier,
                scooter=scooters['SF-002'],
                tariff=tariffs[Tariff.PeriodType.SHIFT],
                units_count=2,
                start_date=today - timedelta(days=6),
                planned_end_date=today - timedelta(days=4),
                actual_end_date=today - timedelta(days=3),
                base_total=Decimal('1200.00'),
                addons_total=Decimal('150.00'),
                deposit_amount=Decimal('2000.00'),
                overdue_fee=Decimal('800.00'),
                final_total=Decimal('2150.00'),
                payment_mock_status=RentalOrder.PaymentMockStatus.PAID_MOCK,
                pdn_consent_accepted=True,
                status=RentalOrder.Status.RETURNED,
            )
            hist_late.addons.set([addons['Шлем защитный']])

            # Брони к выдаче
            res1 = RentalOrder.objects.create(
                courier=courier,
                scooter=scooters['SF-007'],
                tariff=tariffs[Tariff.PeriodType.SHIFT],
                units_count=1,
                start_date=today,
                planned_end_date=today + timedelta(days=1),
                base_total=Decimal('600.00'),
                addons_total=Decimal('450.00'),
                deposit_amount=Decimal('2000.00'),
                overdue_fee=Decimal('0.00'),
                final_total=Decimal('1050.00'),
                payment_mock_status=RentalOrder.PaymentMockStatus.PAID_MOCK,
                pdn_consent_accepted=True,
                status=RentalOrder.Status.RESERVED,
            )
            res1.addons.set([addons['Запасной АКБ']])

            RentalOrder.objects.create(
                courier=courier,
                scooter=scooters['SF-008'],
                tariff=tariffs[Tariff.PeriodType.WEEK],
                units_count=1,
                start_date=today,
                planned_end_date=today + timedelta(days=7),
                base_total=Decimal('3200.00'),
                addons_total=Decimal('0.00'),
                deposit_amount=Decimal('2000.00'),
                overdue_fee=Decimal('0.00'),
                final_total=Decimal('3200.00'),
                payment_mock_status=RentalOrder.PaymentMockStatus.PAID_MOCK,
                pdn_consent_accepted=True,
                status=RentalOrder.Status.RESERVED,
            )

            # Активная аренда в срок
            act_ok = RentalOrder.objects.create(
                courier=courier,
                scooter=scooters['SF-009'],
                tariff=tariffs[Tariff.PeriodType.WEEK],
                units_count=1,
                start_date=today - timedelta(days=2),
                planned_end_date=today + timedelta(days=5),
                base_total=Decimal('3200.00'),
                addons_total=Decimal('300.00'),
                deposit_amount=Decimal('2000.00'),
                overdue_fee=Decimal('0.00'),
                final_total=Decimal('3500.00'),
                payment_mock_status=RentalOrder.PaymentMockStatus.PAID_MOCK,
                pdn_consent_accepted=True,
                status=RentalOrder.Status.ACTIVE,
            )
            act_ok.addons.set([addons['Термокороб курьера']])

            # Активная аренда с текущей просрочкой 2 дня (для демонстрации диспетчеру)
            act_overdue = RentalOrder.objects.create(
                courier=courier,
                scooter=scooters['SF-010'],
                tariff=tariffs[Tariff.PeriodType.SHIFT],
                units_count=1,
                start_date=today - timedelta(days=3),
                planned_end_date=today - timedelta(days=2),
                base_total=Decimal('600.00'),
                addons_total=Decimal('100.00'),
                deposit_amount=Decimal('2000.00'),
                overdue_fee=Decimal('0.00'),
                final_total=Decimal('700.00'),
                payment_mock_status=RentalOrder.PaymentMockStatus.PAID_MOCK,
                pdn_consent_accepted=True,
                status=RentalOrder.Status.ACTIVE,
            )
            act_overdue.addons.set([addons['Держатель телефона']])

        # 7. Заявки на ТО и ремонт (создаём, если очередь пуста)
        if not MaintenanceTicket.objects.exists():
            MaintenanceTicket.objects.create(
                scooter=scooters['SF-011'],
                reporter=dispatcher,
                issue_type=MaintenanceTicket.IssueType.SCHEDULED_TO,
                description='Достигнут межсервисный пробег (520/500 км) и низкий заряд АКБ 16%.',
                status=MaintenanceTicket.Status.NEW,
            )
            MaintenanceTicket.objects.create(
                scooter=scooters['SF-012'],
                reporter=courier,
                mechanic=mechanic,
                issue_type=MaintenanceTicket.IssueType.BRAKES,
                description='Люфт заднего дискового тормоза после интенсивной смены.',
                status=MaintenanceTicket.Status.IN_PROGRESS,
            )
            MaintenanceTicket.objects.create(
                scooter=scooters['SF-003'],
                reporter=dispatcher,
                mechanic=mechanic,
                issue_type=MaintenanceTicket.IssueType.TIRE,
                description='Замена задней покрышки и плановая протяжка рулевой колонки.',
                resolution_notes='Покрышка заменена, рулевая протянута, АКБ заряжен до 92%.',
                status=MaintenanceTicket.Status.DONE,
                closed_at=timezone.now() - timedelta(days=2),
            )

        # 8. Журнал уведомлений-заглушек
        if not NotificationLog.objects.exists():
            NotificationLog.objects.create(
                recipient=courier,
                channel=NotificationLog.Channel.SMS_MOCK,
                message='Бронь на самокат SF-007 (Хаб «Центральный») подтверждена. Оплата-заглушка: 3050.00 ₽.',
            )
            NotificationLog.objects.create(
                recipient=courier,
                channel=NotificationLog.Channel.TG_MOCK,
                message='Напоминание: плановый срок возврата самоката SF-010 истёк. Пожалуйста, верните самокат в Хаб «Восточный».',
            )
            NotificationLog.objects.create(
                recipient=dispatcher,
                channel=NotificationLog.Channel.TG_MOCK,
                message='[IoT-Алерт] Самокат SF-011 требует планового ТО (520/500 км) и зарядки (16%).',
            )

        self.stdout.write(
            self.style.SUCCESS(
                'Демо-данные ScootFleet готовы: 3 хаба, 12 самокатов, 3 тарифа, 4 опции, 4 демо-роли (пароль demo1234).'
            )
        )
