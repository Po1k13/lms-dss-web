"""Layanan rekomendasi: pengumpulan data, run, penyimpanan snapshot, dan hak akses.

Covers: FR-20..FR-23, UC-13, BR-16..BR-23.

Mengumpulkan data lewat service app lain (academics, grading, profiles, competitions), menjalankan engine
murni, lalu menyimpan run beserta snapshot syarat dan bobot (NFR-12). Hanya guru pembina menjalankan
(BR-16); Admin hanya membaca. Pelanggaran akses memunculkan PermissionDenied (handler 403 mencatat audit).
"""

from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404

from academics import services as akademik
from audit import services as audit
from audit.models import EventType
from competitions import services as kompetisi
from competitions.models import Competition
from grading import services as penilaian
from profiles import services as profil
from recommendations import engine
from recommendations.models import (
    Decision,
    Recommendation,
    RecommendationDetail,
    RecommendationReview,
    RecommendationRun,
)


# ---------------- hak akses ----------------
def kompetisi_pembina_atau_403(user, pk) -> Competition:
    """Kompetisi yang dibina `user`; selain itu 403 (404 bila tidak ada)."""
    c = get_object_or_404(Competition.objects.select_related("category", "coach__user"), pk=pk)
    if c.coach.user_id != user.pk:
        raise PermissionDenied
    return c


def kompetisi_dapat_dibaca_atau_403(user, pk) -> Competition:
    """Pembina atau Admin (baca saja) dapat melihat; guru lain dan siswa 403."""
    c = get_object_or_404(Competition.objects.select_related("category", "coach__user"), pk=pk)
    if user.is_admin_role or (user.is_guru_role and c.coach.user_id == user.pk):
        return c
    raise PermissionDenied


def kompetisi_terlihat(user):
    """Kompetisi yang boleh dilihat peringkatnya: milik pembina, atau semuanya untuk Admin."""
    if user.is_admin_role:
        return kompetisi.daftar_kompetisi()
    return kompetisi.kompetisi_dibina(user)


# ---------------- konfigurasi -> engine ----------------
def _label_syarat(r) -> str:
    if r.req_type == "GRADE_LEVEL":
        return f"Jenjang kelas {' atau '.join(r.grade_levels)}"
    if r.req_type == "MIN_SUBJECT_SCORE":
        return f"Nilai akhir {r.subject.name} minimal {engine.polos(r.min_value)}"
    if r.req_type == "MIN_COMPETENCY":
        return f"Rubrik {r.competency.name} minimal {engine.polos(r.min_value)}"
    return f"Prestasi terverifikasi bidang {r.category.name} minimal tingkat {engine.polos(r.min_value)}"


def konfigurasi_engine(c: Competition):
    """(syarat, kriteria) dalam bentuk dataclass engine."""
    syarat = [
        engine.Requirement(
            req_type=r.req_type,
            subject_id=r.subject_id,
            competency_id=r.competency_id,
            category_id=r.category_id,
            grade_levels=tuple(r.grade_levels) if r.grade_levels is not None else None,
            min_value=r.min_value,
            label=_label_syarat(r),
        )
        for r in kompetisi.syarat_kompetisi(c)
    ]
    kriteria = [
        engine.Criterion(k.code, k.weight, tuple(k.related_subject_ids), tuple(k.related_competency_ids))
        for k in kompetisi.kriteria_kompetisi(c)
    ]
    return syarat, kriteria


def _kumpulkan_fakta(c: Competition, tahun, populasi, syarat, kriteria):
    ids = [s.pk for s, _, _ in populasi]
    mapel = {r.subject_id for r in syarat if r.subject_id} | {
        m for k in kriteria for m in k.related_subject_ids
    }
    komp = {r.competency_id for r in syarat if r.competency_id} | {
        m for k in kriteria for m in k.related_competency_ids
    }
    kategori = {c.category_id} | {r.category_id for r in syarat if r.category_id}
    nilai = penilaian.nilai_akhir_massal(tahun, ids, sorted(mapel))
    rubrik = penilaian.rubrik_terbaru_massal(ids, sorted(komp))
    minat = profil.minat_terbaru_massal(ids)
    tertinggi, menunggu = profil.prestasi_massal(ids)
    fakta = []
    for s, jenjang, _kelas in populasi:
        fakta.append(
            engine.StudentFacts(
                student_id=s.pk,
                name=s.user.full_name or s.user.username,
                grade_level=jenjang,
                subject_scores={m: nilai.get((s.pk, m)) for m in mapel},
                rubrics={k: rubrik.get((s.pk, k)) for k in komp},
                interest={k: minat.get(s.pk, {}).get(k) for k in kategori},
                achievement_levels={k: tertinggi.get((s.pk, k), 0) for k in kategori},
                pending_achievements={k: menunggu.get((s.pk, k), 0) for k in kategori},
            )
        )
    return fakta


# ---------------- FR-20 run ----------------
def _desimal(d, dp="0.01"):
    return None if d is None else Decimal(d).quantize(Decimal(dp))


@transaction.atomic
def jalankan_rekomendasi(user, competition_pk) -> RecommendationRun:
    """Jalankan rekomendasi untuk kompetisi yang dibina `user` (FR-20).

    Menolak (ValidationError, tanpa menyimpan apa pun) bila kriteria belum ada atau total bobot bukan 100,
    atau tidak ada periode aktif. Menyimpan snapshot syarat, bobot, dan parameter bersama hasil per siswa.
    """
    c = kompetisi_pembina_atau_403(user, competition_pk)
    syarat, kriteria = konfigurasi_engine(c)
    if not kriteria:
        raise ValidationError("Kompetisi belum memiliki kriteria dan bobot. Minta Admin melengkapinya.")
    try:
        engine.validasi_kriteria(kriteria)
    except ValueError as exc:
        raise ValidationError(f"Konfigurasi kriteria tidak valid: {exc}") from exc
    tahun, populasi = akademik.populasi_aktif()
    if tahun is None:
        raise ValidationError("Tidak ada periode akademik aktif.")
    params = engine.Params(quota=c.quota)
    hasil = engine.jalankan(
        c.category_id, syarat, kriteria, _kumpulkan_fakta(c, tahun, populasi, syarat, kriteria), params
    )
    snap = engine.snapshot(syarat, kriteria, params)
    run = RecommendationRun.objects.create(
        competition=c,
        academic_year=tahun,
        run_by=user,
        snapshot_requirements=snap["requirements"],
        snapshot_criteria=snap["criteria"],
        snapshot_params=snap["params"],
        candidate_count=len(hasil),
    )
    rekomendasi = Recommendation.objects.bulk_create(
        Recommendation(
            run=run,
            student_id=r.student_id,
            status=r.status,
            completeness=_desimal(r.completeness),
            score=r.score,
            rank=r.rank,
            in_quota=r.in_quota,
            failed_requirements=r.failed_requirements,
            missing_data=r.missing_data,
            supporting_factors=r.supporting_factors,
            suggestions=r.suggestions,
        )
        for r in hasil
    )
    ref = {rec.student_id: rec for rec in rekomendasi}
    # SQLite/PostgreSQL mengembalikan pk pada bulk_create (Django >= 4.0 untuk keduanya)
    RecommendationDetail.objects.bulk_create(
        RecommendationDetail(
            recommendation=ref[r.student_id],
            criterion_code=d.code,
            weight=d.weight,
            raw_value=d.raw,
            normalized=d.normalized,
            contribution=d.contribution,
            is_missing=d.missing,
            note=d.note,
        )
        for r in hasil
        for d in r.details
    )
    audit.record(
        EventType.RECOMMENDATION_RUN,
        user=user,
        entity="recommendation_runs",
        entity_id=run.pk,
        after={
            "competition_id": c.pk,
            "candidates": len(hasil),
            "scored": sum(1 for r in hasil if r.score is not None),
        },
        detail=f"Run rekomendasi {c.name} oleh {user.full_name or user.username}.",
    )
    return run


def run_terbaru(competition: Competition) -> RecommendationRun | None:
    return competition.runs.order_by("-run_at", "-id").first()


def hitung_validasi(run: RecommendationRun) -> dict:
    """Jumlah kandidat berperingkat pada `run` per keputusan berlaku; BELUM = belum divalidasi."""
    hasil = {"SETUJUI": 0, "TOLAK": 0, "TINJAU_ULANG": 0, "BELUM": 0}
    ids = list(run.results.filter(rank__isnull=False).values_list("pk", flat=True))
    berlaku = {}
    for r in RecommendationReview.objects.filter(recommendation_id__in=ids).order_by("reviewed_at", "id"):
        berlaku[r.recommendation_id] = r.decision
    for pk in ids:
        hasil[berlaku.get(pk, "BELUM")] += 1
    return hasil


# ---------------- FR-25 / FR-26 validasi (tambah-saja) ----------------
def riwayat_keputusan(rec: Recommendation):
    """Seluruh keputusan atas kandidat, terbaru lebih dulu; baris terbaru = keputusan berlaku (BR-25)."""
    return rec.reviews.select_related("reviewed_by").order_by("-reviewed_at", "-id")


def keputusan_berlaku(rec: Recommendation):
    return riwayat_keputusan(rec).first()


@transaction.atomic
def validasi_kandidat(user, rec_pk, keputusan: str, alasan: str = "") -> RecommendationReview:
    """Setujui, tolak, atau tinjau ulang kandidat (hanya guru pembina); menambah entri baru.

    Alasan wajib untuk TOLAK dan TINJAU_ULANG (BR-24). Hanya kandidat berperingkat yang dapat divalidasi.
    """
    rec = get_object_or_404(
        Recommendation.objects.select_related("run__competition__coach__user", "student__user"), pk=rec_pk
    )
    if rec.run.competition.coach.user_id != user.pk:
        raise PermissionDenied
    alasan = (alasan or "").strip()
    if keputusan not in Decision.values:
        raise ValidationError("Keputusan tidak dikenal.")
    if rec.rank is None:
        raise ValidationError("Hanya kandidat berperingkat yang dapat divalidasi.")
    if keputusan != Decision.SETUJUI and not alasan:
        raise ValidationError("Alasan wajib diisi untuk menolak atau meminta tinjau ulang.")
    sebelumnya = keputusan_berlaku(rec)
    review = RecommendationReview.objects.create(
        recommendation=rec, decision=keputusan, reason=alasan, reviewed_by=user
    )
    audit.record(
        EventType.REVIEW_DECISION,
        user=user,
        entity="recommendation_reviews",
        entity_id=review.pk,
        before={"decision": sebelumnya.decision, "reason": sebelumnya.reason} if sebelumnya else None,
        after={"decision": keputusan, "reason": alasan},
        detail=f"Keputusan atas {rec.student} pada {rec.run.competition.name} (run #{rec.run_id}).",
    )
    return review


# ---------------- komposisi skor untuk tampilan ----------------
def komposisi_skor(rec: Recommendation, details) -> list[dict]:
    """Bagian skor tiap kriteria berdata untuk batang komposisi; lebarnya berjumlah sama dengan skor."""
    isi = sorted((d for d in details if not d.is_missing), key=lambda d: d.criterion_code)
    total = sum((d.contribution or Decimal(0)) for d in isi)
    if rec.score is None or not total:
        return []
    hasil = []
    for d in isi:
        bagian = (d.contribution or Decimal(0)) * rec.score / total
        hasil.append(
            {
                "kode": d.criterion_code.lower(),
                "nama": engine.NAMA_KRITERIA[d.criterion_code],
                "nilai": f"{bagian:.1f}".replace(".", ","),
                "lebar": f"{bagian:.2f}",
            }
        )
    return hasil


# ---------------- FR-27 hasil untuk siswa ----------------
def _dua_desimal(teks: str) -> str:
    """'31.535' -> '31,54' (setengah ke atas, tanpa nol di belakang, koma desimal Indonesia)."""
    return engine.polos(Decimal(teks).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)).replace(".", ",")


def _kalimat_alasan(rec: Recommendation) -> list[str]:
    urut = ("paling besar", "terbesar kedua")
    alasan = [
        f"{f['name']} menyumbang {urut[i]} ({_dua_desimal(f['contribution'])} poin)."
        for i, f in enumerate(rec.supporting_factors)
    ]
    alasan.append("Semua syarat wajib terpenuhi.")
    return alasan


def peluang_naik(rec: Recommendation, details) -> list[dict]:
    """Sumbangan kriteria yang disarankan naik: sekarang, bila mencapai ambang saran, dan maksimumnya."""
    isi = [d for d in details if not d.is_missing]
    total = sum((d.contribution or Decimal(0)) for d in isi)
    bobot = sum((d.weight for d in isi), Decimal(0))
    if rec.score is None or not bobot:
        return []
    ambang = Decimal(str(rec.run.snapshot_params["suggestion_threshold"]))
    faktor = rec.score / total if total else Decimal(100) / bobot
    teks = {s["criterion"]: s["text"] for s in rec.suggestions}
    hasil = []
    for d in sorted(isi, key=lambda d: d.criterion_code):
        if d.criterion_code not in teks:
            continue
        maks = d.weight * faktor
        kini, nanti = d.contribution * faktor, d.weight * ambang * faktor
        hasil.append(
            {
                "kode": d.criterion_code.lower(),
                "nama": engine.NAMA_KRITERIA[d.criterion_code],
                "teks": teks[d.criterion_code],
                "kini": f"{kini:.1f}".replace(".", ","),
                "nanti": f"{nanti:.1f}".replace(".", ","),
                "maks": f"{maks:.1f}".replace(".", ","),
                "lebar_kini": f"{kini / maks * 100:.2f}",
                "lebar_tambah": f"{(nanti - kini) / maks * 100:.2f}",
            }
        )
    return hasil


def hasil_untuk_siswa(student) -> list[dict]:
    """Hasil yang sudah divalidasi untuk `student`, satu per kompetisi (BR-26, TM-10).

    Status "dipilih" = SETUJUI, "belum dipilih" = TOLAK. TINJAU_ULANG dan kandidat tanpa keputusan tidak
    ditampilkan. Tidak memuat peringkat, kuota, atau data siswa lain.
    """
    hasil, terlihat = [], set()
    recs = (
        Recommendation.objects.filter(student=student)
        .select_related("run__competition__coach__user")
        .order_by("-run__run_at", "-run_id")
    )
    for rec in recs:
        c = rec.run.competition
        if c.pk in terlihat:
            continue
        k = keputusan_berlaku(rec)
        if k is None or k.decision == Decision.TINJAU_ULANG:
            continue
        terlihat.add(c.pk)
        rincian = list(rec.details.all())
        hasil.append(
            {
                "kompetisi": c,
                "dipilih": k.decision == Decision.SETUJUI,
                "skor": rec.score,
                "komposisi": komposisi_skor(rec, rincian),
                "naik": peluang_naik(rec, rincian),
                "syarat": [s.get("label") or s["req_type"] for s in rec.run.snapshot_requirements],
                "dihitung_pada": rec.run.run_at,
                "pembina": c.coach.user.full_name or c.coach.user.username,
                "kelengkapan": rec.completeness,
                "alasan": _kalimat_alasan(rec),
                "saran": [s["text"] for s in rec.suggestions],
                "diputuskan_pada": k.reviewed_at,
            }
        )
    return hasil


def kesiapan_data(student) -> dict:
    """Kelengkapan data milik `student` saat hasilnya belum tersedia; bukan hasil run (BR-26)."""
    mapel = penilaian.kartu_mapel(student)
    minat = profil.minat_terbaru(student)
    return {
        "mapel_total": len(mapel),
        "mapel_lengkap": sum(1 for m in mapel if m["lengkap"]),
        "minat_versi": minat[0] if minat else None,
        "prestasi": len(profil.prestasi_terverifikasi(student)),
        "prestasi_menunggu": len(profil.prestasi_menunggu(student)),
    }
