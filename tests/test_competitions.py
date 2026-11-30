"""Tes paket 5.3: FR-17..FR-19 (TC-053..TC-062 dan kasus tepi). ID TC mengikuti SRS Bab 5."""

import pytest
from django.urls import reverse

from audit.models import AuditLog, EventType
from competitions import services
from competitions.models import Competition, CompetitionCriterion, CompetitionRequirement
from grading.models import Competency
from tests.factories import (
    kategori,
    make_admin,
    make_competition,
    make_student,
    make_subject,
    make_teacher,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def dunia():
    admin = make_admin()
    gu, guru = make_teacher("guru1", "Pak Guru")
    gu2, guru2 = make_teacher("guru2", "Bu Guru")
    su, siswa = make_student("siswa1")
    mat = make_subject("MAT", "Matematika")
    fis = make_subject("FIS", "Fisika")
    return dict(admin=admin, gu=gu, guru=guru, gu2=gu2, guru2=guru2, su=su, siswa=siswa, mat=mat, fis=fis)


def _komp(code):
    return Competency.objects.get(code=code)


def _data(dunia, **ubah):
    d = {
        "name": "Olimpiade Matematika Tingkat Kota",
        "organizer": "Dinas Pendidikan (contoh)",
        "category": str(kategori().pk),
        "level": "2",
        "coach": str(dunia["guru"].pk),
        "quota": "3",
        "status": "DIBUKA",
        "registration_start": "2026-11-20",
        "registration_end": "2026-12-05",
        "event_start": "2027-01-15",
        "event_end": "2027-01-16",
        "url": "https://contoh.example/olimpiade",
    }
    d.update(ubah)
    return d


# ---------------- FR-17 ----------------
def test_tc_053_admin_buat_kompetisi_dengan_satu_pembina(client, dunia):
    """Covers: FR-17, UC-12, BR-16."""
    client.force_login(dunia["admin"])
    r = client.post(reverse("competitions:competition-create"), _data(dunia), follow=True)
    assert r.status_code == 200
    c = Competition.objects.get()
    assert c.coach == dunia["guru"] and c.quota == 3 and c.status == "DIBUKA" and c.level == 2
    assert str(c.registration_start) == "2026-11-20"
    assert "Kompetisi berhasil disimpan." in r.content.decode()


def test_tc_054_tanpa_pembina_ditolak(client, dunia):
    """Covers: FR-17, UC-12, BR-16."""
    client.force_login(dunia["admin"])
    r = client.post(reverse("competitions:competition-create"), _data(dunia, coach=""))
    assert "Tetapkan tepat satu guru pembina." in r.content.decode()
    assert not Competition.objects.exists()


def test_pembina_akun_nonaktif_atau_tak_dikenal_ditolak(client, dunia):
    """Covers: FR-17, UC-12."""
    client.force_login(dunia["admin"])
    dunia["gu2"].is_active = False
    dunia["gu2"].save()
    for coach in (str(dunia["guru2"].pk), "99999", "abc"):
        client.post(reverse("competitions:competition-create"), _data(dunia, coach=coach))
    assert not Competition.objects.exists()


def test_tc_055_jadwal_selesai_sebelum_mulai_ditolak(client, dunia):
    """Covers: FR-17, UC-12."""
    client.force_login(dunia["admin"])
    r = client.post(
        reverse("competitions:competition-create"),
        _data(dunia, registration_start="2026-12-10", registration_end="2026-12-01"),
    )
    assert "Pendaftaran selesai tidak boleh sebelum pendaftaran mulai." in r.content.decode()
    r2 = client.post(
        reverse("competitions:competition-create"),
        _data(dunia, event_start="2027-02-02", event_end="2027-02-01"),
    )
    assert "Pelaksanaan selesai tidak boleh sebelum pelaksanaan mulai." in r2.content.decode()
    assert not Competition.objects.exists()


def test_tc_056_guru_dan_siswa_403_lewat_url(client, dunia):
    """Covers: FR-17, UC-12, FR-02."""
    c = make_competition(dunia["guru"])
    urls = [
        reverse("competitions:competition-create"),
        reverse("competitions:competition-edit"),
        reverse("competitions:competition-edit", args=[c.pk]),
        reverse("competitions:requirement-edit", args=[c.pk]),
        reverse("competitions:criteria-edit", args=[c.pk]),
    ]
    for akun in (dunia["gu"], dunia["su"]):
        client.force_login(akun)
        for u in urls:
            assert client.get(u).status_code == 403
        assert client.post(urls[0], _data(dunia)).status_code == 403
    assert Competition.objects.count() == 1
    assert AuditLog.objects.filter(event_type=EventType.ACCESS_DENIED).count() >= 2 * (len(urls) + 1)


@pytest.mark.parametrize(
    "ubah,pesan",
    [
        ({"name": " "}, "Nama kompetisi wajib diisi."),
        ({"organizer": ""}, "Penyelenggara wajib diisi."),
        ({"category": ""}, "Pilih bidang kompetisi."),
        ({"level": "6"}, "Tingkat harus 1 sampai 5."),
        ({"quota": "0"}, "Kuota harus bilangan bulat minimal 1."),
        ({"quota": "abc"}, "Kuota harus bilangan bulat minimal 1."),
        ({"status": "BATAL"}, "Status tidak valid."),
        ({"url": "ftp://x"}, "Tautan tidak valid"),
        ({"registration_start": "31-12-2026"}, "bukan tanggal yang valid"),
    ],
)
def test_kompetisi_isian_tidak_valid_ditolak(client, dunia, ubah, pesan):
    """Covers: FR-17, UC-12."""
    client.force_login(dunia["admin"])
    r = client.post(reverse("competitions:competition-create"), _data(dunia, **ubah))
    assert pesan in r.content.decode()
    assert not Competition.objects.exists()


def test_admin_ubah_kompetisi_dan_daftar(client, dunia):
    """Covers: FR-17, UC-12."""
    c = make_competition(dunia["guru"], "Lama")
    client.force_login(dunia["admin"])
    assert "Lama" in client.get(reverse("competitions:competition-edit")).content.decode()
    form = client.get(reverse("competitions:competition-edit", args=[c.pk])).content.decode()
    assert 'value="Lama"' in form
    client.post(
        reverse("competitions:competition-edit", args=[c.pk]),
        _data(dunia, name="Baru", coach=str(dunia["guru2"].pk)),
    )
    c.refresh_from_db()
    assert c.name == "Baru" and c.coach == dunia["guru2"]


def test_daftar_kosong_menampilkan_empty_state(client, dunia):
    """Covers: FR-17, UC-12 (NFR-05)."""
    client.force_login(dunia["admin"])
    assert "Belum ada kompetisi" in client.get(reverse("competitions:competition-edit")).content.decode()


# ---------------- FR-18 ----------------
def _syarat(dunia, **ubah):
    d = {
        "use_GRADE_LEVEL": "on",
        "grade_levels": ["X", "XI"],
        "use_MIN_SUBJECT_SCORE": "on",
        "subject_MIN_SUBJECT_SCORE": str(dunia["mat"].pk),
        "min_MIN_SUBJECT_SCORE": "80",
        "use_MIN_COMPETENCY": "on",
        "competency_MIN_COMPETENCY": str(_komp("matematika_logika").pk),
        "min_MIN_COMPETENCY": "3",
        "use_MIN_ACHIEVEMENT_LEVEL": "on",
        "category_MIN_ACHIEVEMENT_LEVEL": str(kategori().pk),
        "min_MIN_ACHIEVEMENT_LEVEL": "2",
    }
    d.update(ubah)
    return d


def test_tc_057_empat_syarat_tersimpan(client, dunia):
    """Covers: FR-18, UC-12, BR-17."""
    c = make_competition(dunia["guru"])
    client.force_login(dunia["admin"])
    r = client.post(reverse("competitions:requirement-edit", args=[c.pk]), _syarat(dunia), follow=True)
    assert r.status_code == 200
    tipe = {x.req_type: x for x in c.requirements.all()}
    assert set(tipe) == {"GRADE_LEVEL", "MIN_SUBJECT_SCORE", "MIN_COMPETENCY", "MIN_ACHIEVEMENT_LEVEL"}
    assert tipe["GRADE_LEVEL"].grade_levels == ["X", "XI"]
    assert tipe["MIN_SUBJECT_SCORE"].subject == dunia["mat"] and tipe["MIN_SUBJECT_SCORE"].min_value == 80
    assert tipe["MIN_COMPETENCY"].min_value == 3 and tipe["MIN_ACHIEVEMENT_LEVEL"].category == kategori()
    isi = client.get(reverse("competitions:requirement-edit", args=[c.pk])).content.decode()
    assert 'name="use_MIN_COMPETENCY" id="u-mc" checked' in isi


def test_tc_058_min_competency_5_ditolak_rubrik_1_sampai_4(client, dunia):
    """Covers: FR-18, UC-12, BR-17."""
    c = make_competition(dunia["guru"])
    client.force_login(dunia["admin"])
    for nilai in ("5", "0"):
        r = client.post(
            reverse("competitions:requirement-edit", args=[c.pk]), _syarat(dunia, min_MIN_COMPETENCY=nilai)
        )
        assert "Isi rubrik minimum (1 sampai 4)." in r.content.decode()
    assert not c.requirements.exists()


@pytest.mark.parametrize(
    "ubah,pesan",
    [
        ({"min_MIN_SUBJECT_SCORE": "101"}, "Isi nilai minimum (0 sampai 100)."),
        ({"min_MIN_SUBJECT_SCORE": "abc"}, "Isi nilai minimum (0 sampai 100)."),
        ({"min_MIN_ACHIEVEMENT_LEVEL": "6"}, "Isi tingkat minimum (1 sampai 5)."),
        ({"subject_MIN_SUBJECT_SCORE": ""}, "Pilih mapel, kompetensi, atau bidang"),
        ({"grade_levels": []}, "Pilih minimal satu jenjang kelas."),
    ],
)
def test_syarat_parameter_tidak_valid_ditolak_tanpa_simpan_sebagian(client, dunia, ubah, pesan):
    """Covers: FR-18, UC-12, BR-17."""
    c = make_competition(dunia["guru"])
    client.force_login(dunia["admin"])
    r = client.post(reverse("competitions:requirement-edit", args=[c.pk]), _syarat(dunia, **ubah))
    assert pesan in r.content.decode()
    assert not c.requirements.exists()


def test_tc_059_perubahan_syarat_tercatat_di_audit_log(client, dunia):
    """Covers: FR-18, FR-34, UC-12 (run lama tidak terpengaruh: dibuktikan di tes FR-20)."""
    c = make_competition(dunia["guru"])
    client.force_login(dunia["admin"])
    client.post(reverse("competitions:requirement-edit", args=[c.pk]), _syarat(dunia))
    client.post(
        reverse("competitions:requirement-edit", args=[c.pk]),
        {"use_GRADE_LEVEL": "on", "grade_levels": ["X"]},
    )
    log = AuditLog.objects.filter(event_type=EventType.REQUIREMENT_CHANGE).order_by("id")
    assert log.count() == 2
    pertama, kedua = log[0], log[1]
    assert pertama.user == dunia["admin"] and pertama.entity_id == c.pk and pertama.before == []
    assert len(pertama.after) == 4
    assert len(kedua.before) == 4
    assert kedua.after == [
        {
            "req_type": "GRADE_LEVEL",
            "subject_id": None,
            "competency_id": None,
            "category_id": None,
            "grade_levels": ["X"],
            "min_value": None,
        }
    ]
    assert c.requirements.count() == 1


def test_syarat_dikosongkan_diperbolehkan(client, dunia):
    """Covers: FR-18, UC-12 (kompetisi tanpa syarat: semua siswa lolos filter)."""
    c = make_competition(dunia["guru"])
    client.force_login(dunia["admin"])
    client.post(reverse("competitions:requirement-edit", args=[c.pk]), _syarat(dunia))
    client.post(reverse("competitions:requirement-edit", args=[c.pk]), {})
    assert not c.requirements.exists()


# ---------------- FR-19 ----------------
def _kriteria(dunia, **ubah):
    d = {
        "use_C1": "on",
        "weight_C1": "35",
        "subjects_C1": [str(dunia["mat"].pk)],
        "use_C2": "on",
        "weight_C2": "30",
        "competencies_C2": [str(_komp("matematika_logika").pk), str(_komp("pemecahan_masalah").pk)],
        "use_C3": "on",
        "weight_C3": "20",
        "use_C4": "on",
        "weight_C4": "15",
    }
    d.update(ubah)
    return d


def test_tc_060_template_bidang_dan_simpan_bobot_total_100(client, dunia):
    """Covers: FR-19, UC-12, BR-18."""
    c = make_competition(dunia["guru"])
    client.force_login(dunia["admin"])
    halaman = client.get(reverse("competitions:criteria-edit", args=[c.pk])).content.decode()
    assert "template bidang" in halaman and 'name="weight_C1"' in halaman and 'value="35"' in halaman
    r = client.post(reverse("competitions:criteria-edit", args=[c.pk]), _kriteria(dunia), follow=True)
    assert r.status_code == 200
    k = {x.code: x for x in c.criteria.all()}
    assert [float(k[x].weight) for x in ("C1", "C2", "C3", "C4")] == [35, 30, 20, 15]
    assert k["C1"].related_subject_ids == [dunia["mat"].pk]
    assert len(k["C2"].related_competency_ids) == 2
    setelah = client.get(reverse("competitions:criteria-edit", args=[c.pk])).content.decode()
    assert "Isian awal berasal dari template" not in setelah


def test_tc_061_total_bobot_bukan_100_ditolak_dengan_selisih(client, dunia):
    """Covers: FR-19, UC-12, BR-18."""
    c = make_competition(dunia["guru"])
    client.force_login(dunia["admin"])
    r = client.post(reverse("competitions:criteria-edit", args=[c.pk]), _kriteria(dunia, weight_C4="10"))
    assert "Total bobot harus 100 (saat ini 95; kurang 5)." in r.content.decode()
    r2 = client.post(reverse("competitions:criteria-edit", args=[c.pk]), _kriteria(dunia, weight_C4="20"))
    assert "Total bobot harus 100 (saat ini 105; lebih 5)." in r2.content.decode()
    assert not c.criteria.exists()


def test_tc_062_subset_c1_c2_c4_total_100_diterima(client, dunia):
    """Covers: FR-19, UC-12."""
    c = make_competition(dunia["guru"])
    client.force_login(dunia["admin"])
    data = _kriteria(dunia, weight_C1="50", weight_C2="30", weight_C4="20")
    del data["use_C3"], data["weight_C3"]
    client.post(reverse("competitions:criteria-edit", args=[c.pk]), data)
    assert sorted(c.criteria.values_list("code", flat=True)) == ["C1", "C2", "C4"]


def test_bobot_koma_desimal_dan_audit_kriteria(client, dunia):
    """Covers: FR-19, FR-34, UC-12."""
    c = make_competition(dunia["guru"])
    client.force_login(dunia["admin"])
    client.post(
        reverse("competitions:criteria-edit", args=[c.pk]),
        _kriteria(dunia, weight_C1="34,5", weight_C3="20,5"),
    )
    assert float(c.criteria.get(code="C1").weight) == 34.5
    log = AuditLog.objects.get(event_type=EventType.CRITERIA_CHANGE)
    assert log.before == [] and log.after[0]["weight"] == "34.5" and log.entity_id == c.pk


@pytest.mark.parametrize(
    "ubah,pesan",
    [
        ({"subjects_C1": []}, "C1 memerlukan minimal satu mapel terkait."),
        ({"competencies_C2": []}, "C2 memerlukan minimal satu kompetensi terkait."),
        ({"weight_C3": "0"}, "Bobot C3 harus angka lebih dari 0"),
        ({"weight_C3": "abc"}, "Bobot C3 harus angka lebih dari 0"),
    ],
)
def test_kriteria_isian_tidak_valid_ditolak(client, dunia, ubah, pesan):
    """Covers: FR-19, UC-12."""
    c = make_competition(dunia["guru"])
    client.force_login(dunia["admin"])
    r = client.post(reverse("competitions:criteria-edit", args=[c.pk]), _kriteria(dunia, **ubah))
    assert pesan in r.content.decode()
    assert not c.criteria.exists()


def test_tanpa_kriteria_sama_sekali_ditolak(client, dunia):
    """Covers: FR-19, UC-12."""
    c = make_competition(dunia["guru"])
    client.force_login(dunia["admin"])
    r = client.post(reverse("competitions:criteria-edit", args=[c.pk]), {})
    assert "Tetapkan minimal satu kriteria." in r.content.decode()


def test_template_bidang_untuk_robotika_dan_umum(dunia):
    """Covers: FR-19, UC-12 (TM-01): bobot dan pemetaan template per bidang."""
    fis, inf = dunia["fis"], make_subject("INF", "Informatika")
    robotika = make_competition(dunia["guru"], "Robotika", category=kategori("robotika_rekayasa"))
    t = services.template_untuk(robotika)
    assert [t[k]["weight"] for k in ("C1", "C2", "C3", "C4")] == [30, 30, 25, 15]
    assert sorted(t["C1"]["subjects"]) == sorted([fis.pk, inf.pk])
    assert sorted(t["C2"]["competencies"]) == sorted(
        [_komp("pemrograman_teknologi").pk, _komp("pemecahan_masalah").pk]
    )
    umum = make_competition(dunia["guru"], "Olahraga", category=kategori("olahraga"))
    assert [v["weight"] for v in services.template_untuk(umum).values()] == [25, 25, 25, 25]


def test_batasan_model_database_syarat_dan_kriteria(dunia):
    """Covers: FR-18, FR-19 (CHECK ck_req_params dan ck_crit_*)."""
    from django.db import IntegrityError, transaction

    c = make_competition(dunia["guru"])
    with pytest.raises(IntegrityError), transaction.atomic():
        CompetitionRequirement.objects.create(
            competition=c, req_type="MIN_COMPETENCY", competency=_komp("sains"), min_value=5
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        CompetitionRequirement.objects.create(competition=c, req_type="GRADE_LEVEL")
    with pytest.raises(IntegrityError), transaction.atomic():
        CompetitionCriterion.objects.create(competition=c, code="C5", weight=10)
    CompetitionCriterion.objects.create(competition=c, code="C1", weight=10)
    with pytest.raises(IntegrityError), transaction.atomic():
        CompetitionCriterion.objects.create(competition=c, code="C1", weight=20)
