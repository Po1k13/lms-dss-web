"""Tes sistem: demo path langkah 1-7 (Keputusan-Proyek.md §1a) dari database kosong + seed_demo.

Seluruh langkah memakai Django test client lewat halaman dan form yang sama dengan pengguna: login nyata
(kata sandi akun demo dari DEMO_PASSWORD), POST form, dan pemeriksaan keluaran HTML. Covers: UC-01..UC-19.
"""

import json
import re

import pytest
from django.core.management import call_command
from django.urls import reverse

from academics.models import ClassMember, TeachingAssignment
from accounts.models import Student, User
from audit.models import AuditLog, EventType
from competitions.models import Competition
from grading.models import AssessmentComponent, Competency, Grade, StudentCompetency
from profiles.models import Achievement, InterestCategory, StudentInterest
from recommendations.models import Recommendation, RecommendationReview, RecommendationRun

pytestmark = pytest.mark.django_db

NAMA_KOMPETISI = "Olimpiade Matematika Tingkat Kota (Uji Integrasi)"


@pytest.fixture
def seeded():
    call_command("seed_demo", "--seed", "42")


def _masuk(client, username, password, tujuan):
    client.logout()
    r = client.post(
        reverse("accounts:session-login"), {"username": username, "password": password}, follow=True
    )
    assert r.redirect_chain[-1][0] == reverse(tujuan), f"{username} tidak diarahkan ke {tujuan}"
    assert r.status_code == 200
    return r


def _teks(r):
    return r.content.decode()


def test_demo_path_langkah_1_sampai_7(client, seeded, password):
    ac = {k: User.objects.get(username=k) for k in ("admin_demo", "guru_demo", "siswa_demo")}
    siswa = Student.objects.get(user=ac["siswa_demo"])
    guru = ac["guru_demo"].teacher
    mat = TeachingAssignment.objects.get(
        teacher=guru,
        subject__code="MAT",
        school_class__name="X-A",
        school_class__academic_year__is_active=True,
    )

    # ---- Langkah 1: Admin membuat kompetisi, pembina, syarat wajib, dan bobot ----
    r = _masuk(client, "admin_demo", password, "dashboard:admin-view")
    assert "Dashboard Admin" in _teks(r)
    kategori = InterestCategory.objects.get(code="akademik_olimpiade")
    r = client.post(
        reverse("competitions:competition-create"),
        {
            "name": NAMA_KOMPETISI,
            "organizer": "Dinas Pendidikan (contoh)",
            "category": kategori.pk,
            "level": 2,
            "coach": guru.pk,
            "quota": 3,
            "status": "DIBUKA",
            "registration_start": "2026-11-20",
            "registration_end": "2026-12-05",
            "event_start": "2027-01-15",
            "event_end": "2027-01-16",
        },
        follow=True,
    )
    assert "Kompetisi berhasil disimpan." in _teks(r)
    komp = Competition.objects.get(name=NAMA_KOMPETISI)
    assert komp.coach == guru
    mat_subject = mat.subject
    ml = Competency.objects.get(code="matematika_logika")
    r = client.post(
        reverse("competitions:requirement-edit", args=[komp.pk]),
        {
            "use_GRADE_LEVEL": "on",
            "grade_levels": ["X", "XI"],
            "use_MIN_SUBJECT_SCORE": "on",
            "subject_MIN_SUBJECT_SCORE": mat_subject.pk,
            "min_MIN_SUBJECT_SCORE": "80",
            "use_MIN_COMPETENCY": "on",
            "competency_MIN_COMPETENCY": ml.pk,
            "min_MIN_COMPETENCY": "3",
        },
        follow=True,
    )
    assert "Syarat wajib tersimpan" in _teks(r)
    halaman = _teks(client.get(reverse("competitions:criteria-edit", args=[komp.pk])))  # template bidang
    assert "template bidang" in halaman and 'value="35"' in halaman
    pm = Competency.objects.get(code="pemecahan_masalah")
    r = client.post(
        reverse("competitions:criteria-edit", args=[komp.pk]),
        {
            "use_C1": "on", "weight_C1": "35", "subjects_C1": [mat_subject.pk],
            "use_C2": "on", "weight_C2": "30", "competencies_C2": [ml.pk, pm.pk],
            "use_C3": "on", "weight_C3": "20",
            "use_C4": "on", "weight_C4": "15",
        },
        follow=True,
    )  # fmt: skip
    assert "Kriteria dan bobot tersimpan" in _teks(r)
    assert komp.criteria.count() == 4 and komp.requirements.count() == 3

    # ---- Langkah 2: Guru membuka dan memperbarui nilai serta penilaian kompetensi ----
    _masuk(client, "guru_demo", password, "dashboard:teacher-view")
    halaman = _teks(client.get(reverse("grading:grade-input") + f"?ta={mat.pk}"))
    assert "Input Nilai" in halaman or "Input nilai" in halaman
    uas = AssessmentComponent.objects.get(teaching_assignment=mat, name="UAS")
    nilai_lama = Grade.objects.filter(component=uas, student=siswa).first()
    nilai_baru = "95" if nilai_lama is None or str(nilai_lama.score) != "95.00" else "94"
    client.post(reverse("grading:grade-input"), {"ta": mat.pk, f"n_{siswa.pk}_{uas.pk}": nilai_baru})
    assert Grade.objects.get(component=uas, student=siswa).score == int(nilai_baru)
    kelas = mat.school_class
    client.post(
        reverse("grading:competency-assess"),
        {"siswa": siswa.pk, "kelas": kelas.pk, f"r_{ml.pk}": "4", f"c_{ml.pk}": "Mahir pada demo"},
    )
    assert StudentCompetency.objects.filter(student=siswa, competency=ml, rubric=4).exists()
    assert AuditLog.objects.filter(event_type=EventType.GRADE_CHANGE, user=ac["guru_demo"]).exists()

    # ---- Langkah 3: Siswa mengisi kuesioner dan mengajukan prestasi; guru memverifikasi ----
    _masuk(client, "siswa_demo", password, "dashboard:student-view")
    versi_awal = StudentInterest.objects.filter(student=siswa).order_by("-version").first().version
    jawab = {f"m_{k.pk}": "3" for k in InterestCategory.objects.all()}
    jawab[f"m_{kategori.pk}"] = "5"
    r = client.post(reverse("profiles:interest-fill"), jawab, follow=True)
    assert f"versi {versi_awal + 1}" in _teks(r)
    r = client.post(
        reverse("profiles:achievement-create"),
        {
            "name": "Juara 1 Olimpiade Matematika Sekolah (Uji)",
            "category": kategori.pk,
            "level": 2,
            "year": 2026,
            "rank": "Juara 1",
            "evidence_url": "https://contoh.example/bukti-uji",
        },
        follow=True,
    )
    assert "menunggu verifikasi" in _teks(r)
    prestasi = Achievement.objects.get(student=siswa, name__startswith="Juara 1 Olimpiade Matematika Sekolah")
    assert prestasi.status == "MENUNGGU"
    _masuk(client, "guru_demo", password, "dashboard:teacher-view")
    r = client.post(
        reverse("profiles:achievement-verify", args=[prestasi.pk]), {"aksi": "verifikasi"}, follow=True
    )
    assert "diverifikasi" in _teks(r)
    prestasi.refresh_from_db()
    assert prestasi.status == "TERVERIFIKASI" and prestasi.verified_by == ac["guru_demo"]

    # ---- Langkah 4: Guru pembina menjalankan rekomendasi, membuka peringkat dan alasan ----
    r = client.post(reverse("recommendations:run-create"), {"kompetisi": komp.pk}, follow=True)
    isi = _teks(r)
    assert "Rekomendasi selesai dijalankan" in isi and "Peringkat kandidat" in isi
    run = RecommendationRun.objects.get(competition=komp)
    assert run.candidate_count == 90 and run.snapshot_params["quota"] == 3
    ranked = list(run.results.filter(rank__isnull=False).order_by("rank").select_related("student__user"))
    assert len(ranked) >= 3 and ranked[0].rank == 1 and ranked[0].in_quota
    skor = [r.score for r in ranked]
    assert skor == sorted(skor, reverse=True)
    milik = run.results.get(student=siswa)
    assert milik.status == "MEMENUHI" and milik.rank is not None  # nilai UAS 95 + kompetensi 4 + minat 5
    detail = _teks(client.get(reverse("recommendations:candidate-detail", args=[milik.pk])))
    assert "Faktor pendukung" in detail and "Status syarat wajib" in detail and 'id="grafik-data"' in detail

    # ---- Langkah 5: Guru menyetujui 2 kandidat dan menolak 1 dengan alasan ----
    setuju = [milik] + [r for r in ranked if r.pk != milik.pk][:1]
    tolak = [r for r in ranked if r.pk not in {s.pk for s in setuju}][0]
    for rec in setuju:
        client.post(reverse("recommendations:review-create", args=[rec.pk]), {"keputusan": "SETUJUI"})
    r = client.post(
        reverse("recommendations:review-create", args=[tolak.pk]),
        {"keputusan": "TOLAK", "alasan": "Kuota terbatas; prioritas bukti prestasi lebih tinggi"},
        follow=True,
    )
    assert "Keputusan tersimpan: Ditolak." in _teks(r)
    assert RecommendationReview.objects.filter(recommendation__run=run).count() == 3
    assert RecommendationReview.objects.filter(recommendation__run=run, decision="SETUJUI").count() == 2

    # ---- Langkah 6: Siswa melihat status dan saran pengembangan ----
    _masuk(client, "siswa_demo", password, "dashboard:student-view")
    r = client.get(reverse("recommendations:result-view"))
    isi = _teks(r)
    assert NAMA_KOMPETISI in isi and "Dipilih" in isi and "Saran pengembangan" in isi
    assert 'label">Peringkat' not in isi and "Dalam kuota" not in isi  # peringkat/kuota disembunyikan
    assert tolak.student.user.full_name not in isi  # tanpa data siswa lain
    assert client.get(reverse("recommendations:result-view", args=[tolak.student_id])).status_code == 403

    # ---- Langkah 7: Admin membuka dashboard dan audit log ----
    _masuk(client, "admin_demo", password, "dashboard:admin-view")
    dash = _teks(client.get(reverse("dashboard:admin-view")))
    m = re.search(r'id="stat-disetujui">(\d+)<', dash)
    assert m and int(m.group(1)) == 2
    g = json.loads(re.search(r'id="grafik-data" type="application/json">(.*?)</script>', dash, re.S).group(1))
    seri = {s["label"]: s["data"] for s in g["validasi"]["seri"]}
    assert NAMA_KOMPETISI in g["validasi"]["labels"]
    i = g["validasi"]["labels"].index(NAMA_KOMPETISI)
    assert (seri["Disetujui"][i], seri["Ditolak"][i]) == (2, 1)
    audit = _teks(client.get(reverse("audit:log-list")))
    for jenis in (
        EventType.LOGIN,
        EventType.GRADE_CHANGE,
        EventType.COMPETENCY_CHANGE,
        EventType.REQUIREMENT_CHANGE,
        EventType.CRITERIA_CHANGE,
        EventType.RECOMMENDATION_RUN,
        EventType.REVIEW_DECISION,
    ):
        assert AuditLog.objects.filter(event_type=jenis).exists(), jenis
    assert "<code>REVIEW_DECISION</code>" in audit or "<code>RECOMMENDATION_RUN</code>" in audit
    base = reverse("recommendations:candidate-list") + f"?kompetisi={komp.pk}"
    baca = _teks(client.get(base))
    assert "baca saja" in baca and "Jalankan rekomendasi" not in baca
    # data inti tidak ikut berubah oleh Admin; riwayat tidak dapat diubah lewat UI
    assert Recommendation.objects.filter(run=run).count() == 90
    assert ClassMember.objects.filter(student=siswa).exists()
