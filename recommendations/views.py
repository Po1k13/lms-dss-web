"""View rekomendasi untuk guru pembina dan Admin (baca saja). Covers: FR-20..FR-24, UC-13, UC-14."""

from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from academics.models import ClassMember
from accounts.models import Role
from config.permissions import role_required
from recommendations import engine, services
from recommendations.models import FilterStatus, Recommendation, RecommendationRun

KRITERIA_NAMA = engine.NAMA_KRITERIA


def _tabs(aktif, c=None, run=None):
    if c is None:
        return []
    q = f"?kompetisi={c.pk}"
    isi = [
        (
            "peringkat",
            "Peringkat",
            reverse("recommendations:candidate-list") + q + (f"&run={run.pk}" if run else ""),
        ),
        ("riwayat", "Riwayat run", reverse("recommendations:run-history") + q),
    ]
    return [{"label": label, "url": url, "active": key == aktif} for key, label, url in isi]


def _desimal(teks):
    try:
        return Decimal(str(teks).strip().replace(",", "."))
    except InvalidOperation:
        return None


def _pilih_kompetisi(request):
    """Kompetisi dari parameter `kompetisi` (403 bila tidak berhak); bawaan: kompetisi pertama."""
    pk = request.GET.get("kompetisi")
    if pk and pk.isdigit():
        return services.kompetisi_dapat_dibaca_atau_403(request.user, int(pk))
    return services.kompetisi_terlihat(request.user).first()


# ---------------- FR-20 ----------------
@role_required(Role.GURU)
def run_create(request):
    if request.method == "POST":
        pk = request.POST.get("kompetisi", "")
        if not pk.isdigit():
            messages.error(request, "Pilih kompetisi yang akan dijalankan.")
        else:
            try:
                run = services.jalankan_rekomendasi(request.user, int(pk))
            except ValidationError as exc:
                messages.error(request, exc.messages[0])
            else:
                messages.success(
                    request,
                    f"Rekomendasi selesai dijalankan untuk {run.candidate_count} siswa. "
                    "Hasil menunggu validasi Anda.",
                )
                return redirect(
                    f"{reverse('recommendations:candidate-list')}?kompetisi={run.competition_id}&run={run.pk}"
                )
    daftar = []
    for c in services.kompetisi_terlihat(request.user):
        terbaru = services.run_terbaru(c)
        daftar.append({"c": c, "run": terbaru})
    return render(request, "recommendations/run_create.html", {"daftar": daftar})


# ---------------- FR-24 ----------------
def _keputusan_berlaku(rec_ids):
    from recommendations.models import RecommendationReview

    hasil = {}
    for r in RecommendationReview.objects.filter(recommendation_id__in=rec_ids).order_by("reviewed_at", "id"):
        hasil[r.recommendation_id] = r
    return hasil


@role_required(Role.GURU, Role.ADMIN)
def candidate_list(request):
    c = _pilih_kompetisi(request)
    ctx = {
        "semua": services.kompetisi_terlihat(request.user),
        "c": c,
        "baca_saja": request.user.is_admin_role,
    }
    if c is None:
        return render(request, "recommendations/candidate_list.html", ctx)
    run = None
    if request.GET.get("run", "").isdigit():
        run = get_object_or_404(RecommendationRun, pk=int(request.GET["run"]), competition=c)
    else:
        run = services.run_terbaru(c)
    ctx.update({"run": run, "tabs": _tabs("peringkat", c, run)})
    if run is None:
        return render(request, "recommendations/candidate_list.html", ctx)
    hasil = list(run.results.select_related("student__user").prefetch_related("details"))
    kelas_siswa = dict(
        ClassMember.objects.filter(
            school_class__academic_year=run.academic_year_id, student_id__in=[r.student_id for r in hasil]
        ).values_list("student_id", "school_class__name")
    )
    keputusan = _keputusan_berlaku([r.pk for r in hasil])
    baris = []
    for r in hasil:
        k = keputusan.get(r.pk)
        baris.append(
            {
                "r": r,
                "kelas": kelas_siswa.get(r.student_id, "–"),
                "keputusan": k,
                "komposisi": services.komposisi_skor(r, r.details.all()),
            }
        )
    # filter (FR-24)
    f_kelas = request.GET.get("kelas", "")
    f_min, f_maks = _desimal(request.GET.get("skor_min", "")), _desimal(request.GET.get("skor_maks", ""))
    f_val, f_status = request.GET.get("validasi", ""), request.GET.get("status", "")
    if f_kelas:
        baris = [b for b in baris if b["kelas"] == f_kelas]
    if f_min is not None:
        baris = [b for b in baris if b["r"].score is not None and b["r"].score >= f_min]
    if f_maks is not None:
        baris = [b for b in baris if b["r"].score is not None and b["r"].score <= f_maks]
    if f_status in FilterStatus.values:
        baris = [b for b in baris if b["r"].status == f_status]
    if f_val == "belum":
        baris = [b for b in baris if b["keputusan"] is None]
    elif f_val in ("SETUJUI", "TOLAK", "TINJAU_ULANG"):
        baris = [b for b in baris if b["keputusan"] and b["keputusan"].decision == f_val]
    urutan = {
        s: i for i, s in enumerate(["MEMENUHI", "DATA_TIDAK_CUKUP", "PERLU_DILENGKAPI", "TIDAK_MEMENUHI"])
    }
    baris.sort(
        key=lambda b: (
            b["r"].rank is None,
            b["r"].rank or 0,
            urutan.get(b["r"].status, 9),
            b["r"].student.user.full_name,
        )
    )
    ctx.update(
        {
            "baris": baris,
            "berperingkat": [b for b in baris if b["r"].rank is not None],
            "tanpa_peringkat": [b for b in baris if b["r"].rank is None],
            "kelas_pilihan": sorted(set(kelas_siswa.values())),
            "f": {
                "kelas": f_kelas,
                "skor_min": request.GET.get("skor_min", ""),
                "skor_maks": request.GET.get("skor_maks", ""),
                "validasi": f_val,
                "status": f_status,
            },
            "status_pilihan": FilterStatus.choices,
            "belum_divalidasi": sum(1 for r in hasil if r.rank is not None and r.pk not in keputusan),
            "total_hasil": len(hasil),
        }
    )
    return render(request, "recommendations/candidate_list.html", ctx)


# ---------------- FR-23, FR-24 ----------------
@role_required(Role.GURU, Role.ADMIN)
def candidate_detail(request, pk):
    rec = get_object_or_404(
        Recommendation.objects.select_related("student__user", "run__competition__category", "run__run_by"),
        pk=pk,
    )
    c = services.kompetisi_dapat_dibaca_atau_403(request.user, rec.run.competition_id)
    run = rec.run
    rincian = []
    for d in rec.details.order_by("criterion_code"):
        rincian.append(
            {
                "d": d,
                "nama": KRITERIA_NAMA[d.criterion_code],
                "skala": engine.SKALA[d.criterion_code],
            }
        )
    syarat = []
    gagal = {f["label"]: f for f in rec.failed_requirements}
    kosong = {f.get("label"): f for f in rec.missing_data if "label" in f}
    for s in run.snapshot_requirements:
        label = s.get("label") or s["req_type"]
        if label in gagal:
            syarat.append({"label": label, "keadaan": "gagal", "aktual": gagal[label].get("actual")})
        elif label in kosong:
            syarat.append({"label": label, "keadaan": "kosong", "aktual": None})
        else:
            syarat.append({"label": label, "keadaan": "ok", "aktual": None})
    grafik = {
        "labels": [f"{b['d'].criterion_code} {b['nama']}" for b in rincian if not b["d"].is_missing],
        "kontribusi": [float(b["d"].contribution) for b in rincian if not b["d"].is_missing],
        "maks": [float(b["d"].weight) for b in rincian if not b["d"].is_missing],
    }
    return render(
        request,
        "recommendations/candidate_detail.html",
        {
            "rec": rec,
            "run": run,
            "c": c,
            "rincian": rincian,
            "syarat": syarat,
            "komposisi": services.komposisi_skor(rec, [b["d"] for b in rincian]),
            "grafik": grafik,
            "total_kontribusi": sum((b["d"].contribution or 0) for b in rincian),
            "tabs": _tabs("peringkat", c, run),
            "baca_saja": request.user.is_admin_role,
            "ambang_kelengkapan": run.snapshot_params["completeness_threshold"],
            "bisa_validasi": request.user.is_guru_role and rec.rank is not None,
            "riwayat": services.riwayat_keputusan(rec),
        },
    )


# ---------------- FR-26 ----------------
@role_required(Role.GURU, Role.ADMIN)
def run_history(request):
    c = _pilih_kompetisi(request)
    daftar = []
    if c is not None:
        for run in c.runs.select_related("run_by", "academic_year").order_by("-run_at", "-id"):
            hasil = list(run.results.values_list("status", "rank", "in_quota"))
            daftar.append(
                {
                    "run": run,
                    "memenuhi": sum(1 for s, _, _ in hasil if s == "MEMENUHI"),
                    "kuota": sum(1 for _, _, q in hasil if q),
                }
            )
    return render(
        request,
        "recommendations/run_history.html",
        {
            "semua": services.kompetisi_terlihat(request.user),
            "c": c,
            "daftar": daftar,
            "tabs": _tabs("riwayat", c),
        },
    )


# ---------------- FR-25 ----------------
@role_required(Role.GURU)
def review_create(request, pk):
    """Validasi kandidat oleh guru pembina; selain pembina 403 + audit. Hanya POST."""
    if request.method != "POST":
        return redirect("recommendations:candidate-detail", pk=pk)
    try:
        review = services.validasi_kandidat(
            request.user, pk, request.POST.get("keputusan", ""), request.POST.get("alasan", "")
        )
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    else:
        messages.success(request, f"Keputusan tersimpan: {review.get_decision_display()}.")
    return redirect("recommendations:candidate-detail", pk=pk)


# ---------------- FR-27 ----------------
@role_required(Role.SISWA)
def result_view(request, student_id=None):
    """Hasil rekomendasi milik siswa yang login; siswa diambil dari akun, bukan dari URL (BR-12, NFR-03)."""
    student = getattr(request.user, "student", None)
    if student is None or (student_id is not None and student_id != student.pk):
        raise PermissionDenied
    hasil = services.hasil_untuk_siswa(student)
    siap = None if hasil else services.kesiapan_data(student)
    return render(request, "recommendations/result_view.html", {"hasil": hasil, "siap": siap})
