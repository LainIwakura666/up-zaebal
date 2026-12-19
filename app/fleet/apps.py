"""Конфигурация Django-приложения fleet."""

from django.apps import AppConfig


class FleetConfig(AppConfig):
    """Конфигурация приложения управления парком электросамокатов."""

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'fleet'
    verbose_name = 'Парк ScootFleet'
