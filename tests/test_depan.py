"""Halaman depan publik."""

import pytest
from django.urls import reverse

from accounts.models import Role, User


@pytest.mark.django_db
def test_pengunjung_melihat_halaman_depan(client):
    """Covers: NFR-05."""
    r = client.get("/")
    html = r.content.decode()
    assert r.status_code == 200 and "Kenapa dia yang terpilih?" in html
    assert reverse("accounts:session-login") in html
    for k in ("c1", "c2", "c3", "c4"):
        assert f'id="b-{k}"' in html


@pytest.mark.django_db
def test_pengguna_masuk_diarahkan_ke_dashboard(client):
    """Covers: FR-01."""
    client.force_login(User.objects.create_user("g", "x", role=Role.ADMIN))
    r = client.get("/", follow=True)
    assert r.redirect_chain[-1][0] == reverse("dashboard:admin-view")


def test_beranda_tetap_terproteksi(client):
    """Covers: FR-02."""
    assert reverse("accounts:session-login") in client.get(reverse("home")).headers["Location"]
