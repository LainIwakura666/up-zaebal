"""Доменные модели сервиса аренды и ТО электросамокатов ScootFleet."""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone


class UserProfile(models.Model):
    """Профиль пользователя с ролью доступа в системе ScootFleet."""

    class Role(models.TextChoices):
        COURIER = 'courier', 'Курьер'
        DISPATCHER = 'dispatcher', 'Диспетчер'
        MECHANIC = 'mechanic', 'Механик'
        ADMIN = 'admin', 'Администратор'

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='profile',
        verbose_name='Пользователь',
    )
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.COURIER,
        db_index=True,
        verbose_name='Роль',
    )
    phone = models.CharField(
        max_length=32,
        blank=True,
        default='',
        verbose_name='Телефон',
    )
    courier_badge_id = models.CharField(
        max_length=32,
        blank=True,
        default='',
        verbose_name='ID курьера',
    )

    class Meta:
        verbose_name = 'Профиль пользователя'
        verbose_name_plural = 'Профили пользователей'
        ordering = ['user__username']

    def __str__(self) -> str:
        return f'{self.user.username} ({self.get_role_display()})'

    @property
    def role_badge_class(self) -> str:
        """Возвращает CSS-класс бейджа Bootstrap для роли."""
        mapping = {
            self.Role.COURIER: 'bg-info text-dark',
            self.Role.DISPATCHER: 'bg-primary',
            self.Role.MECHANIC: 'bg-warning text-dark',
            self.Role.ADMIN: 'bg-dark',
        }
        return mapping.get(self.role, 'bg-secondary')


class Hub(models.Model):
    """Хаб (пункт выдачи, зарядки и приёмки электросамокатов)."""

    name = models.CharField(max_length=120, unique=True, verbose_name='Название хаба')
    address = models.CharField(max_length=255, verbose_name='Адрес')
    capacity_slots = models.PositiveIntegerField(default=20, verbose_name='Вместимость слотов')

    class Meta:
        verbose_name = 'Хаб'
        verbose_name_plural = 'Хабы'
        ordering = ['name']

    def __str__(self) -> str:
        return self.name


class Scooter(models.Model):
    """Единица электросамоката в парке с телеметрией и статусом жизненного цикла."""

    class Status(models.TextChoices):
        AVAILABLE = 'available', 'Доступен'
        RESERVED = 'reserved', 'Забронирован'
        RENTED = 'rented', 'В аренде'
        MAINTENANCE = 'maintenance', 'На ТО'
        RETIRED = 'retired', 'Списан'

    inventory_code = models.CharField(
        max_length=32,
        unique=True,
        verbose_name='Инвентарный код',
    )
    model_name = models.CharField(max_length=120, verbose_name='Модель')
    hub = models.ForeignKey(
        Hub,
        on_delete=models.PROTECT,
        related_name='scooters',
        verbose_name='Хаб приписки',
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.AVAILABLE,
        db_index=True,
        verbose_name='Статус',
    )
    battery_pct = models.PositiveSmallIntegerField(
        default=100,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        verbose_name='Заряд АКБ (%)',
    )
    mileage_km = models.PositiveIntegerField(default=0, verbose_name='Общий пробег (км)')
    km_since_service = models.PositiveIntegerField(
        default=0,
        verbose_name='Пробег с последнего ТО (км)',
    )
    service_interval_km = models.PositiveIntegerField(
        default=500,
        validators=[MinValueValidator(1)],
        verbose_name='Интервал ТО (км)',
    )

    class Meta:
        verbose_name = 'Электросамокат'
        verbose_name_plural = 'Электросамокаты'
        ordering = ['inventory_code']

    def __str__(self) -> str:
        return f'{self.inventory_code} — {self.model_name}'

    @property
    def needs_service(self) -> bool:
        """Возвращает True при превышении интервала ТО или низком заряде АКБ (< 20%)."""
        return self.km_since_service >= self.service_interval_km or self.battery_pct < 20

    @property
    def km_until_service(self) -> int:
        """Остаток пробега до планового ТО."""
        return max(0, self.service_interval_km - self.km_since_service)

    @property
    def status_badge_class(self) -> str:
        """CSS-класс бейджа Bootstrap для статуса самоката."""
        mapping = {
            self.Status.AVAILABLE: 'bg-success',
            self.Status.RESERVED: 'bg-warning text-dark',
            self.Status.RENTED: 'bg-primary',
            self.Status.MAINTENANCE: 'bg-danger',
            self.Status.RETIRED: 'bg-secondary',
        }
        return mapping.get(self.status, 'bg-secondary')

    @property
    def battery_badge_class(self) -> str:
        """CSS-класс индикатора уровня заряда АКБ."""
        if self.battery_pct >= 60:
            return 'bg-success'
        if self.battery_pct >= 20:
            return 'bg-warning text-dark'
        return 'bg-danger'


class Tariff(models.Model):
    """Тариф аренды электросамоката для курьеров."""

    class PeriodType(models.TextChoices):
        SHIFT = 'shift', 'Смена'
        WEEK = 'week', 'Неделя'
        MONTH = 'month', 'Месяц'

    name = models.CharField(max_length=100, unique=True, verbose_name='Название тарифа')
    period_type = models.CharField(
        max_length=20,
        choices=PeriodType.choices,
        default=PeriodType.SHIFT,
        verbose_name='Тип периода',
    )
    duration_days = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
        verbose_name='Длительность периода (дней)',
    )
    base_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
        verbose_name='Базовая стоимость (₽)',
    )
    overdue_daily_fee = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
        verbose_name='Штраф за день просрочки (₽)',
    )
    deposit_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
        verbose_name='Возвратный залог (₽)',
    )

    class Meta:
        verbose_name = 'Тариф'
        verbose_name_plural = 'Тарифы'
        ordering = ['duration_days', 'base_price']

    def __str__(self) -> str:
        return f'{self.name} — {self.base_price} ₽'


class AddonOption(models.Model):
    """Дополнительная опция комплектации аренды."""

    name = models.CharField(max_length=100, unique=True, verbose_name='Название опции')
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
        verbose_name='Стоимость (₽)',
    )
    description = models.TextField(blank=True, default='', verbose_name='Описание')

    class Meta:
        verbose_name = 'Дополнительная опция'
        verbose_name_plural = 'Дополнительные опции'
        ordering = ['name']

    def __str__(self) -> str:
        return f'{self.name} (+{self.price} ₽)'


class RentalOrder(models.Model):
    """Заказ бронирования и аренды электросамоката."""

    class PaymentMockStatus(models.TextChoices):
        PENDING = 'pending', 'Ожидает оплаты'
        PAID_MOCK = 'paid_mock', 'Оплачено (заглушка)'
        REFUNDED_MOCK = 'refunded_mock', 'Возврат (заглушка)'

    class Status(models.TextChoices):
        RESERVED = 'reserved', 'Забронирован'
        ACTIVE = 'active', 'Активна'
        RETURNED = 'returned', 'Завершена'
        CANCELLED = 'cancelled', 'Отменена'

    courier = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='rental_orders',
        verbose_name='Курьер',
    )
    scooter = models.ForeignKey(
        Scooter,
        on_delete=models.PROTECT,
        related_name='rental_orders',
        verbose_name='Самокат',
    )
    tariff = models.ForeignKey(
        Tariff,
        on_delete=models.PROTECT,
        related_name='rental_orders',
        verbose_name='Тариф',
    )
    addons = models.ManyToManyField(
        AddonOption,
        blank=True,
        related_name='rental_orders',
        verbose_name='Доп. опции',
    )
    units_count = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
        verbose_name='Количество периодов',
    )
    start_date = models.DateField(verbose_name='Дата начала')
    planned_end_date = models.DateField(verbose_name='Плановая дата возврата')
    actual_end_date = models.DateField(
        null=True,
        blank=True,
        verbose_name='Фактическая дата возврата',
    )
    base_total = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name='Стоимость по тарифу (₽)',
    )
    addons_total = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name='Стоимость опций (₽)',
    )
    deposit_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name='Залог (₽)',
    )
    overdue_fee = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name='Доплата за просрочку (₽)',
    )
    final_total = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name='Итоговая стоимость аренды (₽)',
    )
    payment_mock_status = models.CharField(
        max_length=20,
        choices=PaymentMockStatus.choices,
        default=PaymentMockStatus.PENDING,
        verbose_name='Статус оплаты (заглушка)',
    )
    pdn_consent_accepted = models.BooleanField(
        default=False,
        verbose_name='Согласие 152-ФЗ подтверждено',
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.RESERVED,
        db_index=True,
        verbose_name='Статус заказа',
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Создан')

    class Meta:
        verbose_name = 'Заказ аренды'
        verbose_name_plural = 'Заказы аренды'
        ordering = ['-created_at', '-id']

    def __str__(self) -> str:
        return f'Заказ #{self.id} — {self.scooter.inventory_code} ({self.get_status_display()})'

    @property
    def is_overdue(self) -> bool:
        """Проверяет, просрочен ли плановый возврат."""
        if self.status in (self.Status.RESERVED, self.Status.ACTIVE):
            return timezone.localdate() > self.planned_end_date
        if self.status == self.Status.RETURNED and self.actual_end_date:
            return self.actual_end_date > self.planned_end_date
        return False

    @property
    def overdue_days(self) -> int:
        """Количество дней просрочки (0, если возвращён или идёт в срок)."""
        ref_date = self.actual_end_date or timezone.localdate()
        if ref_date > self.planned_end_date and self.status != self.Status.CANCELLED:
            return (ref_date - self.planned_end_date).days
        return 0

    @property
    def total_with_deposit(self) -> Decimal:
        """Итого к оплате с учётом возвратного залога."""
        return (self.final_total + self.deposit_amount).quantize(Decimal('0.01'))

    @property
    def status_badge_class(self) -> str:
        """CSS-класс бейджа Bootstrap для статуса заказа."""
        mapping = {
            self.Status.RESERVED: 'bg-warning text-dark',
            self.Status.ACTIVE: 'bg-primary',
            self.Status.RETURNED: 'bg-success',
            self.Status.CANCELLED: 'bg-secondary',
        }
        return mapping.get(self.status, 'bg-secondary')


class MaintenanceTicket(models.Model):
    """Заявка на техническое обслуживание или ремонт электросамоката."""

    class IssueType(models.TextChoices):
        BATTERY = 'battery', 'Проблема с АКБ / низкий заряд'
        BRAKES = 'brakes', 'Тормозная система'
        TIRE = 'tire', 'Колесо / прокол'
        ELECTRONICS = 'electronics', 'Электроника / контроллер'
        SCHEDULED_TO = 'scheduled_to', 'Плановое ТО по пробегу'
        OTHER = 'other', 'Другая неисправность'

    class Status(models.TextChoices):
        NEW = 'new', 'Новая'
        IN_PROGRESS = 'in_progress', 'В работе'
        DONE = 'done', 'Завершена'

    scooter = models.ForeignKey(
        Scooter,
        on_delete=models.PROTECT,
        related_name='maintenance_tickets',
        verbose_name='Самокат',
    )
    related_order = models.ForeignKey(
        RentalOrder,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='maintenance_tickets',
        verbose_name='Связанный заказ',
    )
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='reported_tickets',
        verbose_name='Инициатор',
    )
    mechanic = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_tickets',
        verbose_name='Механик',
    )
    issue_type = models.CharField(
        max_length=32,
        choices=IssueType.choices,
        default=IssueType.OTHER,
        verbose_name='Тип проблемы',
    )
    description = models.TextField(verbose_name='Описание проблемы')
    resolution_notes = models.TextField(
        blank=True,
        default='',
        verbose_name='Акт выполненных работ',
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.NEW,
        db_index=True,
        verbose_name='Статус заявки',
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Создана')
    closed_at = models.DateTimeField(null=True, blank=True, verbose_name='Закрыта')

    class Meta:
        verbose_name = 'Заявка на ТО'
        verbose_name_plural = 'Заявки на ТО'
        ordering = ['-created_at', '-id']

    def __str__(self) -> str:
        return f'Тикет #{self.id} — {self.scooter.inventory_code} ({self.get_status_display()})'

    @property
    def status_badge_class(self) -> str:
        """CSS-класс бейджа Bootstrap для статуса заявки ТО."""
        mapping = {
            self.Status.NEW: 'bg-danger',
            self.Status.IN_PROGRESS: 'bg-warning text-dark',
            self.Status.DONE: 'bg-success',
        }
        return mapping.get(self.status, 'bg-secondary')


class NotificationLog(models.Model):
    """Журнал уведомлений-заглушек (имитация SMS и Telegram)."""

    class Channel(models.TextChoices):
        SMS_MOCK = 'SMS_MOCK', 'SMS (заглушка)'
        TG_MOCK = 'TG_MOCK', 'Telegram (заглушка)'

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
        verbose_name='Получатель',
    )
    channel = models.CharField(
        max_length=20,
        choices=Channel.choices,
        default=Channel.SMS_MOCK,
        verbose_name='Канал',
    )
    message = models.TextField(verbose_name='Текст уведомления')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Отправлено')

    class Meta:
        verbose_name = 'Уведомление (заглушка)'
        verbose_name_plural = 'Журнал уведомлений (заглушка)'
        ordering = ['-created_at', '-id']

    def __str__(self) -> str:
        return f'[{self.channel}] {self.recipient.username}: {self.message[:40]}'
