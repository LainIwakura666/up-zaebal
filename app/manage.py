#!/usr/bin/env python
"""Утилита командной строки Django для проекта ScootFleet."""

import os
import sys
from pathlib import Path


def main() -> None:
    """Точка входа для административных команд Django."""
    # Поддержка локально предзагруженных зависимостей из ../.pylibs при запуске без venv
    pylibs_dir = Path(__file__).resolve().parent.parent / '.pylibs'
    if pylibs_dir.exists() and str(pylibs_dir) not in sys.path:
        sys.path.insert(0, str(pylibs_dir))

    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'scootfleet.settings')
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)


if __name__ == '__main__':
    main()
