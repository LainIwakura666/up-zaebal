"""Декораторы ролевого разграничения доступа (RBAC) для представлений ScootFleet."""

from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied

from .context_processors import get_user_role
from .models import UserProfile


def role_required(*allowed_roles: str):
    """Ограничивает доступ к view только пользователям с указанными ролями."""

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())

            user_role = get_user_role(request.user)
            if request.user.is_superuser or user_role in allowed_roles or user_role == UserProfile.Role.ADMIN:
                return view_func(request, *args, **kwargs)

            raise PermissionDenied('Недостаточно прав для доступа к этому разделу.')

        return _wrapped

    return decorator
