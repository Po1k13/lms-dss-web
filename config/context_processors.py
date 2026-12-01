"""Context processor lintas-modul: banner DEMO_MODE (NFR-10) dan menu per role."""

from django.conf import settings
from django.urls import NoReverseMatch, reverse

from competitions.models import Competition
from config.menu import MENU


def demo_mode(request):
    return {"DEMO_MODE": settings.DEMO_MODE, "ONLINE": settings.ONLINE}


def navigation(request):
    """Menu sidebar sesuai role. Butir tanpa route terdaftar ditampilkan nonaktif (segera hadir)."""
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {}
    groups = []
    current = request.resolver_match.view_name if request.resolver_match else ""
    pembina = user.role == "GURU" and Competition.objects.filter(coach__user=user).exists()
    for title, items in MENU.get(user.role, []):
        if title == "Pembina kompetisi" and not pembina:  # menu muncul bila guru menjadi pembina (TM-02)
            continue
        rows = []
        for label, route, tag in items:
            url = None
            if route:
                try:
                    url = reverse(route)
                except NoReverseMatch:
                    url = None
            if url is None and not settings.DEMO_MODE:  # tampilan bersih: tanpa butir "Segera"
                continue
            rows.append(
                {
                    "label": label,
                    "ikon": route,
                    "url": url,
                    "tag": tag,
                    "active": bool(route)
                    and (route == current or (route == "home" and current.startswith("dashboard:"))),
                }
            )
        if rows:
            groups.append({"title": title, "items": rows})
    return {"menu_groups": groups}
