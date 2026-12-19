"""Регистрация моделей ScootFleet в административной панели Django."""

from django.contrib import admin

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


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'role', 'phone', 'courier_badge_id')
    list_filter = ('role',)
    search_fields = ('user__username', 'user__first_name', 'user__last_name', 'phone', 'courier_badge_id')


@admin.register(Hub)
class HubAdmin(admin.ModelAdmin):
    list_display = ('name', 'address', 'capacity_slots')
    search_fields = ('name', 'address')


@admin.register(Scooter)
class ScooterAdmin(admin.ModelAdmin):
    list_display = (
        'inventory_code',
        'model_name',
        'hub',
        'status',
        'battery_pct',
        'mileage_km',
        'km_since_service',
        'service_interval_km',
    )
    list_filter = ('status', 'hub')
    search_fields = ('inventory_code', 'model_name')


@admin.register(Tariff)
class TariffAdmin(admin.ModelAdmin):
    list_display = ('name', 'period_type', 'duration_days', 'base_price', 'overdue_daily_fee', 'deposit_amount')
    list_filter = ('period_type',)
    search_fields = ('name',)


@admin.register(AddonOption)
class AddonOptionAdmin(admin.ModelAdmin):
    list_display = ('name', 'price', 'description')
    search_fields = ('name',)


@admin.register(RentalOrder)
class RentalOrderAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'courier',
        'scooter',
        'tariff',
        'status',
        'payment_mock_status',
        'start_date',
        'planned_end_date',
        'actual_end_date',
        'final_total',
        'overdue_fee',
        'pdn_consent_accepted',
    )
    list_filter = ('status', 'payment_mock_status', 'pdn_consent_accepted', 'tariff')
    search_fields = ('courier__username', 'scooter__inventory_code')
    readonly_fields = ('created_at',)
    filter_horizontal = ('addons',)


@admin.register(MaintenanceTicket)
class MaintenanceTicketAdmin(admin.ModelAdmin):
    list_display = ('id', 'scooter', 'issue_type', 'status', 'reporter', 'mechanic', 'created_at', 'closed_at')
    list_filter = ('status', 'issue_type')
    search_fields = ('scooter__inventory_code', 'description', 'resolution_notes')
    readonly_fields = ('created_at', 'closed_at')


@admin.register(NotificationLog)
class NotificationLogAdmin(admin.ModelAdmin):
    list_display = ('id', 'recipient', 'channel', 'message', 'created_at')
    list_filter = ('channel',)
    search_fields = ('recipient__username', 'message')
    readonly_fields = ('created_at',)
