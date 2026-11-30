"""Tes paket 5.2: FR-14..FR-16 (TC-043..TC-052 dan kasus tepi). ID TC mengikuti SRS Bab 5."""

from html import escape

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from audit.models import AuditLog, EventType
from profiles import services
from profiles.models import Achievement, InterestCategory, StudentInterest
from tests.factories import (
    add_member,
    make_admin,
    make_assignment,
    make_class,
    make_student,
    make_subject,
    make_teacher,
    make_year,
)

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"


@pytest.fixture
def dunia():
    """Guru1 mengampu X-A (siswa1, siswa2); guru2 mengampu XI-A (siswa Luar)."""
    year = make_year()
    xa, xib = make_class(year, "X-A"), make_class(year, "XI-A", "XI")
    mat = make_subject()
    gu, guru = make_teacher("guru1")
    gu2, guru2 = make_teacher("guru2")
    make_assignment(guru, mat, xa)
    make_assignment(guru2, mat, xib)
    su1, s1 = make_student("siswa1", "Siswa Satu")
    su2, s2 = make_student("siswa2", "Siswa Dua")
    su3, s3 = make_student("luar", "Siswa Luar")
    add_member(xa, s1), add_member(xa, s2), add_member(xib, s3)
    return dict(gu=gu, gu2=gu2, su1=su1, s1=s1, su2=su2, s2=s2, su3=su3, s3=s3, admin=make_admin())


def _kat():
    return list(InterestCategory.objects.order_by("id"))


def _isi(skor=3, **ubah):
    data = {f"m_{k.pk}": str(skor) for k in _kat()}
    data.update(ubah)
    return data


def _data_prestasi(**ubah):
    d = {
        "name": "Juara 2 Olimpiade Sains Kota",
        "category": str(_kat()[1].pk),
        "level": "2",
        "year": "2025",
        "rank": "Juara 2",
        "evidence_url": "https://contoh.example/sertifikat",
    }
    d.update(ubah)
    return d


def _buat_prestasi(student, **ubah):
    return services.ajukan_prestasi(student, _data_prestasi(**ubah))


def test_sembilan_kategori_referensi_ada():
    """Covers: FR-14, UC-09 (data referensi lewat migrasi data, §4.1)."""
    assert InterestCategory.objects.count() == 9
    assert InterestCategory.objects.filter(name="Akademik & olimpiade").exists()


# ---------------- FR-14 ----------------
def test_tc_043_siswa_isi_kuesioner_tersimpan_versi_bertanggal(client, dunia):
    """Covers: FR-14, UC-09, BR-13."""
    client.force_login(dunia["su1"])
    r = client.post(reverse("profiles:interest-fill"), _isi(4), follow=True)
    assert r.status_code == 200
    baris = StudentInterest.objects.filter(student=dunia["s1"])
    assert baris.count() == 9
    assert {b.version for b in baris} == {1}
    assert {b.score for b in baris} == {4}
    assert all(b.submitted_at and b.data_source == "manual" for b in baris)
    assert "versi 1" in r.content.decode()


def test_tc_044_kategori_kosong_atau_skor_di_luar_rentang_ditolak(client, dunia):
    """Covers: FR-14, UC-09, TM-12."""
    client.force_login(dunia["su1"])
    kat = _kat()
    data = _isi(3)
    del data[f"m_{kat[0].pk}"]
    data[f"m_{kat[1].pk}"] = "6"
    data[f"m_{kat[2].pk}"] = "0"
    data[f"m_{kat[3].pk}"] = "abc"
    r = client.post(reverse("profiles:interest-fill"), data)
    isi = r.content.decode()
    assert r.status_code == 200
    assert not StudentInterest.objects.filter(student=dunia["s1"]).exists()  # tidak ada simpan sebagian
    assert escape(f"Pilih skor untuk kategori {kat[0].name}.") in isi
    assert escape(f"Skor {kat[1].name} harus bilangan bulat 1 sampai 5.") in isi
    assert "harus bilangan bulat 1 sampai 5" in isi


def test_tc_045_isi_ulang_membuat_versi_baru_versi_lama_tetap(client, dunia):
    """Covers: FR-14, UC-09, BR-13."""
    client.force_login(dunia["su1"])
    client.post(reverse("profiles:interest-fill"), _isi(2))
    client.post(reverse("profiles:interest-fill"), _isi(5))
    s1 = dunia["s1"]
    assert StudentInterest.objects.filter(student=s1, version=1).count() == 9
    assert {b.score for b in StudentInterest.objects.filter(student=s1, version=1)} == {2}
    versi, skor, _ = services.minat_terbaru(s1)
    assert versi == 2 and set(skor.values()) == {5}


def test_minat_belum_diisi_adalah_kosong_bukan_nol(dunia):
    """Covers: FR-14, UC-09 (data kosong tidak pernah menjadi nol)."""
    assert services.minat_terbaru(dunia["s1"]) is None


def test_minat_hanya_milik_sendiri_tanpa_parameter_siswa(client, dunia):
    """Covers: FR-14, UC-09, BR-12 (siswa diambil dari akun login; parameter siswa diabaikan)."""
    client.force_login(dunia["su1"])
    data = _isi(3)
    data["student"] = str(dunia["s2"].pk)
    client.post(reverse("profiles:interest-fill"), data)
    assert StudentInterest.objects.filter(student=dunia["s2"]).count() == 0
    assert StudentInterest.objects.filter(student=dunia["s1"]).count() == 9


def test_minat_guru_dan_admin_ditolak_403(client, dunia):
    """Covers: FR-14, UC-09, FR-02."""
    for akun in (dunia["gu"], dunia["admin"]):
        client.force_login(akun)
        assert client.get(reverse("profiles:interest-fill")).status_code == 403
        assert client.post(reverse("profiles:interest-fill"), _isi(3)).status_code == 403
    assert AuditLog.objects.filter(event_type=EventType.ACCESS_DENIED).count() >= 4


def test_minat_form_terisi_versi_terbaru(client, dunia):
    """Covers: FR-14, UC-09."""
    client.force_login(dunia["su1"])
    client.post(reverse("profiles:interest-fill"), _isi(2))
    isi = client.get(reverse("profiles:interest-fill")).content.decode()
    assert "Menyimpan akan membuat <strong>versi 2</strong>" in isi
    assert isi.count("checked") == 9


# ---------------- FR-15 ----------------
def test_tc_046_siswa_ajukan_prestasi_status_menunggu(client, dunia):
    """Covers: FR-15, UC-10, BR-14."""
    client.force_login(dunia["su1"])
    r = client.post(reverse("profiles:achievement-create"), _data_prestasi(), follow=True)
    assert r.status_code == 200
    a = Achievement.objects.get(student=dunia["s1"])
    assert a.status == "MENUNGGU" and a.verified_by is None
    assert (a.level, a.year, a.rank) == (2, 2025, "Juara 2")
    assert "Menunggu" in r.content.decode()


def test_tc_046_bukti_berkas_valid_tersimpan(client, dunia):
    """Covers: FR-15, UC-10, TM-24."""
    client.force_login(dunia["su1"])
    data = _data_prestasi(evidence_url="")
    data["evidence_file"] = SimpleUploadedFile(
        "piagam.pdf", b"%PDF-1.4 contoh", content_type="application/pdf"
    )
    client.post(reverse("profiles:achievement-create"), data)
    a = Achievement.objects.get(student=dunia["s1"])
    assert a.evidence_file.name.startswith("bukti_prestasi/") and a.evidence_file.name.endswith(".pdf")


def test_tc_047_tanpa_bukti_ditolak(client, dunia):
    """Covers: FR-15, UC-10."""
    client.force_login(dunia["su1"])
    r = client.post(reverse("profiles:achievement-create"), _data_prestasi(evidence_url=""))
    assert "Isi bukti berupa berkas atau tautan." in r.content.decode()
    assert not Achievement.objects.exists()


@pytest.mark.parametrize("tahun", ["1989", "2101", "abc", "", "2999"])
def test_tc_047_tahun_tidak_valid_ditolak(client, dunia, tahun):
    """Covers: FR-15, UC-10."""
    client.force_login(dunia["su1"])
    r = client.post(reverse("profiles:achievement-create"), _data_prestasi(year=tahun))
    assert "Tahun" in r.content.decode()
    assert not Achievement.objects.exists()


def test_tc_047_tahun_depan_ditolak(client, dunia):
    """Covers: FR-15, UC-10."""
    client.force_login(dunia["su1"])
    r = client.post(reverse("profiles:achievement-create"), _data_prestasi(year="2100"))
    assert "Tahun tidak boleh melebihi tahun berjalan." in r.content.decode()


def test_prestasi_berkas_jenis_atau_ukuran_salah_ditolak(dunia):
    """Covers: FR-15, UC-10, TM-24 (pdf/png/jpg, maksimal 5 MB)."""
    from django.core.exceptions import ValidationError

    exe = SimpleUploadedFile("virus.exe", b"x")
    with pytest.raises(ValidationError) as e1:
        services.ajukan_prestasi(dunia["s1"], _data_prestasi(evidence_url=""), exe)
    assert "Jenis berkas harus PDF, PNG, atau JPG." in e1.value.message_dict["evidence_file"]
    besar = SimpleUploadedFile("besar.png", b"0" * (5 * 1024 * 1024 + 1))
    with pytest.raises(ValidationError) as e2:
        services.ajukan_prestasi(dunia["s1"], _data_prestasi(evidence_url=""), besar)
    assert "Ukuran berkas maksimal 5 MB." in e2.value.message_dict["evidence_file"]
    pas = SimpleUploadedFile("pas.png", b"0" * (5 * 1024 * 1024))
    assert services.ajukan_prestasi(dunia["s1"], _data_prestasi(evidence_url=""), pas).pk


@pytest.mark.parametrize(
    "ubah,pesan",
    [
        ({"name": "  "}, "Nama prestasi wajib diisi."),
        ({"level": "6"}, "Tingkat harus 1 sampai 5."),
        ({"level": "0"}, "Tingkat harus 1 sampai 5."),
        ({"category": ""}, "Pilih bidang prestasi."),
        ({"category": "9999"}, "Pilih bidang prestasi."),
        ({"evidence_url": "javascript:alert(1)"}, "Tautan tidak valid"),
        ({"evidence_url": "bukan url"}, "Tautan tidak valid"),
    ],
)
def test_prestasi_isian_tidak_valid_ditolak(client, dunia, ubah, pesan):
    """Covers: FR-15, UC-10."""
    client.force_login(dunia["su1"])
    r = client.post(reverse("profiles:achievement-create"), _data_prestasi(**ubah))
    assert pesan in r.content.decode()
    assert not Achievement.objects.exists()


def test_tc_048_siswa_hanya_melihat_prestasi_miliknya(client, dunia):
    """Covers: FR-15, UC-10, BR-12, NFR-03."""
    _buat_prestasi(dunia["s1"], name="Milik Satu")
    _buat_prestasi(dunia["s2"], name="Milik Dua")
    client.force_login(dunia["su1"])
    isi = client.get(reverse("profiles:achievement-create")).content.decode()
    assert "Milik Satu" in isi and "Milik Dua" not in isi


def test_bukti_berkas_hanya_pemilik_dan_guru_kelas(client, dunia):
    """Covers: FR-15, UC-10, NFR-03 (IDOR berkas bukti)."""
    a = services.ajukan_prestasi(
        dunia["s1"],
        _data_prestasi(evidence_url=""),
        SimpleUploadedFile("b.pdf", b"%PDF isi"),
    )
    url = reverse("profiles:achievement-evidence", args=[a.pk])
    client.force_login(dunia["su1"])
    assert client.get(url).status_code == 200
    client.force_login(dunia["gu"])
    assert client.get(url).status_code == 200
    for lain in (dunia["su2"], dunia["gu2"], dunia["admin"]):
        client.force_login(lain)
        assert client.get(url).status_code == 403
    assert AuditLog.objects.filter(event_type=EventType.ACCESS_DENIED).count() == 3


def test_bukti_tautan_saja_404_untuk_unduh_berkas(client, dunia):
    """Covers: FR-15, UC-10."""
    a = _buat_prestasi(dunia["s1"])
    client.force_login(dunia["su1"])
    assert client.get(reverse("profiles:achievement-evidence", args=[a.pk])).status_code == 404


def test_prestasi_guru_ditolak_403(client, dunia):
    """Covers: FR-15, UC-10, FR-02."""
    client.force_login(dunia["gu"])
    assert client.get(reverse("profiles:achievement-create")).status_code == 403


# ---------------- FR-16 ----------------
def test_tc_049_guru_verifikasi_prestasi_terverifikasi_dipakai_spk(client, dunia):
    """Covers: FR-16, UC-11, BR-14."""
    a = _buat_prestasi(dunia["s1"])
    client.force_login(dunia["gu"])
    r = client.post(reverse("profiles:achievement-verify", args=[a.pk]), {"aksi": "verifikasi"}, follow=True)
    assert r.status_code == 200
    a.refresh_from_db()
    assert a.status == "TERVERIFIKASI" and a.verified_by == dunia["gu"] and a.verified_at
    assert list(services.prestasi_terverifikasi(dunia["s1"])) == [a]


def test_tc_050_tolak_tanpa_catatan_ditolak_dengan_pesan(client, dunia):
    """Covers: FR-16, UC-11, BR-15."""
    a = _buat_prestasi(dunia["s1"])
    client.force_login(dunia["gu"])
    for catatan in ("", "   "):
        r = client.post(
            reverse("profiles:achievement-verify", args=[a.pk]),
            {"aksi": "tolak", "catatan": catatan},
            follow=True,
        )
        assert "Catatan penolakan wajib diisi." in r.content.decode()
    a.refresh_from_db()
    assert a.status == "MENUNGGU" and a.verified_by is None


def test_guru_tolak_dengan_catatan_tersimpan(client, dunia):
    """Covers: FR-16, UC-11, BR-15."""
    a = _buat_prestasi(dunia["s1"])
    client.force_login(dunia["gu"])
    client.post(
        reverse("profiles:achievement-verify", args=[a.pk]),
        {"aksi": "tolak", "catatan": "Bukti tidak terbaca"},
    )
    a.refresh_from_db()
    assert a.status == "DITOLAK" and a.verification_note == "Bukti tidak terbaca"
    assert not services.prestasi_terverifikasi(dunia["s1"]).exists()
    client.force_login(dunia["su1"])
    assert "Bukti tidak terbaca" in client.get(reverse("profiles:achievement-create")).content.decode()


def test_tc_051_siswa_di_luar_kelas_diampu_403_dan_audit(client, dunia):
    """Covers: FR-16, UC-11, BR-06."""
    a = _buat_prestasi(dunia["s3"])  # siswa XI-A, bukan kelas guru1
    client.force_login(dunia["gu"])
    url = reverse("profiles:achievement-verify", args=[a.pk])
    assert client.get(url).status_code == 403
    assert client.post(url, {"aksi": "verifikasi"}).status_code == 403
    a.refresh_from_db()
    assert a.status == "MENUNGGU"
    assert AuditLog.objects.filter(event_type=EventType.ACCESS_DENIED, user=dunia["gu"]).count() == 2


def test_verifikasi_siswa_dan_admin_ditolak_403(client, dunia):
    """Covers: FR-16, UC-11, FR-02."""
    a = _buat_prestasi(dunia["s1"])
    url = reverse("profiles:achievement-verify", args=[a.pk])
    for akun in (dunia["su1"], dunia["admin"]):
        client.force_login(akun)
        assert client.get(reverse("profiles:achievement-verify")).status_code == 403
        assert client.post(url, {"aksi": "verifikasi"}).status_code == 403
    a.refresh_from_db()
    assert a.status == "MENUNGGU"


def test_daftar_verifikasi_hanya_kelas_diampu(client, dunia):
    """Covers: FR-16, UC-11, BR-06."""
    _buat_prestasi(dunia["s1"], name="Dalam Kelas")
    _buat_prestasi(dunia["s3"], name="Luar Kelas")
    client.force_login(dunia["gu"])
    isi = client.get(reverse("profiles:achievement-verify")).content.decode()
    assert "Dalam Kelas" in isi and "Luar Kelas" not in isi


def test_prestasi_final_tidak_diubah_revisi_pengajuan_baru(client, dunia):
    """Covers: FR-16, UC-11, TM-28."""
    a = _buat_prestasi(dunia["s1"])
    client.force_login(dunia["gu"])
    url = reverse("profiles:achievement-verify", args=[a.pk])
    client.post(url, {"aksi": "verifikasi"})
    r = client.post(url, {"aksi": "tolak", "catatan": "salah"}, follow=True)
    assert "sudah diputuskan" in r.content.decode()
    a.refresh_from_db()
    assert a.status == "TERVERIFIKASI" and a.verification_note == ""


def test_aksi_tidak_dikenal_ditolak(client, dunia):
    """Covers: FR-16, UC-11."""
    a = _buat_prestasi(dunia["s1"])
    client.force_login(dunia["gu"])
    r = client.post(reverse("profiles:achievement-verify", args=[a.pk]), {"aksi": "hapus"}, follow=True)
    assert "Aksi tidak dikenal." in r.content.decode()
    a.refresh_from_db()
    assert a.status == "MENUNGGU"


def test_post_tanpa_pk_404(client, dunia):
    """Covers: FR-16, UC-11."""
    client.force_login(dunia["gu"])
    assert client.post(reverse("profiles:achievement-verify"), {"aksi": "verifikasi"}).status_code == 404


def test_tc_052_prestasi_menunggu_tidak_dihitung_dan_ditandai(dunia):
    """Covers: FR-16, UC-11, BR-14 (service yang akan dipakai SPK pada paket 5.3)."""
    a_menunggu = _buat_prestasi(dunia["s1"], name="Menunggu")
    a_ok = _buat_prestasi(dunia["s1"], name="Sah")
    services.putuskan_prestasi(dunia["gu"], a_ok.pk, "verifikasi")
    assert list(services.prestasi_terverifikasi(dunia["s1"])) == [a_ok]
    assert list(services.prestasi_menunggu(dunia["s1"])) == [a_menunggu]
    # tanpa prestasi terverifikasi: kumpulan kosong (dibaca SPK sebagai 0 menurut aturan C4), bukan galat
    assert not services.prestasi_terverifikasi(dunia["s2"]).exists()


def test_constraint_database_prestasi(dunia):
    """Covers: FR-15, FR-16 (CHECK bukti terisi, tolak wajib catatan, konsistensi verifikator)."""
    from django.db import IntegrityError, transaction

    a = _buat_prestasi(dunia["s1"])
    with pytest.raises(IntegrityError), transaction.atomic():
        Achievement.objects.filter(pk=a.pk).update(evidence_url="")
    with pytest.raises(IntegrityError), transaction.atomic():
        Achievement.objects.filter(pk=a.pk).update(status="DITOLAK", verified_by=dunia["gu"])
    with pytest.raises(IntegrityError), transaction.atomic():
        Achievement.objects.filter(pk=a.pk).update(status="TERVERIFIKASI")
