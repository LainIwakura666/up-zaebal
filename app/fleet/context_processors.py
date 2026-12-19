"""Контекст-процессор панели быстрого переключения демо-ролей."""

from .models import UserProfile

DEMO_ACCOUNTS = [
    {
        'username': 'courier1',
        'label': 'Курьер',
        'badge': 'bg-info text-dark',
        'target': 'fleet:courier',
    },
    {
        'username': 'dispatcher1',
        'label': 'Диспетчер',
        'badge': 'bg-primary',
        'target': 'fleet:dispatcher',
    },
    {
        'username': 'mechanic1',
        'label': 'Механик',
        'badge': 'bg-warning text-dark',
        'target': 'fleet:mechanic',
    },
    {
        'username': 'admin1',
        'label': 'Администратор',
        'badge': 'bg-dark',
        'target': 'fleet:analytics',
    },
]


def get_user_role(user) -> str | None:
    """Безопасно извлекает роль пользователя из UserProfile или суперпользователя."""
    if not user or not user.is_authenticated:
        return None
    try:
        return user.profile.role
    except UserProfile.DoesNotExist:
        if user.is_superuser:
            return UserProfile.Role.ADMIN
        return None


def demo_role_context(request) -> dict:
    """Передаёт в шаблоны список демо-ролей и текущую роль пользователя."""
    user = getattr(request, 'user', None)
    role = get_user_role(user)
    role_label = None
    role_badge_class = 'bg-secondary'

    if user and user.is_authenticated:
        try:
            profile = user.profile
            role_label = profile.get_role_display()
            role_badge_class = profile.role_badge_class
        except UserProfile.DoesNotExist:
            if user.is_superuser:
                role_label = 'Администратор'
                role_badge_class = 'bg-dark'

    return {
        'demo_accounts': DEMO_ACCOUNTS,
        'current_user_role': role,
        'current_user_role_label': role_label,
        'current_user_role_badge': role_badge_class,
    }
