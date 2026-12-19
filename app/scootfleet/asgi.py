"""ASGI-конфигурация проекта ScootFleet."""

import os
from django.core.asgi import get_asgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'scootfleet.settings')
application = get_asgi_application()
