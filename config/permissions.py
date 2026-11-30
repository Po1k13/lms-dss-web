"""RBAC lintas-modul (Desain-Arsitektur.md §4.1). Dipakai di setiap view; tidak mengimpor model app mana pun.

Pelanggaran hak memunculkan PermissionDenied; handler 403 terpusat (`config.views.permission_denied`)
menampilkan halaman 403 dan mencatat ACCESS_DENIED di audit log (BR-02).
"""

from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied


def role_required(*roles):
    """Izinkan hanya pengguna login dengan salah satu role; belum login diarahkan ke halaman login."""

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if request.user.role not in roles:
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapper

    return decorator
