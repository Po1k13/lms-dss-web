"""View penilaian dan kompetensi. Covers: FR-08..FR-13, UC-05..UC-08."""

import re

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from academics.models import ClassMember, SchoolClass
from accounts.models import Role, Student
from config.permissions import role_required
from grading import services
from grading.models import AssessmentComponent, Competency


def _tabs(aktif, ta):
    q = f"?ta={ta.pk}" if ta else ""
    isi = [
        ("komponen", "Komponen dan bobot", "grading:component-edit"),
        ("nilai", "Input nilai", "grading:grade-input"),
        ("rekap", "Rekap nilai akhir", "grading:final-view"),
        ("riwayat", "Riwayat perubahan", "grading:grade-history"),
    ]
    return [{"label": label, "url": reverse(route) + q, "active": key == aktif} for key, label, route in isi]


def _pilih_penugasan(request):
    pk = request.GET.get("ta") or request.POST.get("ta")
    if pk and str(pk).isdigit():
        return services.penugasan_guru(request.user, int(pk))
    return None


def _konteks(request, aktif):
    ta = _pilih_penugasan(request)
    return ta, {
        "daftar": services.daftar_penugasan(request.user),
        "ta": ta,
        "tabs": _tabs(aktif, ta),
        "aktif": aktif,
    }


# ---------------- FR-08 ----------------
@role_required(Role.GURU)
def component_edit(request):
    ta, ctx = _konteks(request, "komponen")
    if ta and request.method == "POST":
        baris = list(zip(request.POST.getlist("nama"), request.POST.getlist("bobot"), strict=False))
        try:
            services.simpan_komponen(ta, baris)
        except ValidationError as exc:
            messages.error(request, exc.messages[0])
            ctx["baris"] = [{"nama": n, "bobot": b} for n, b in baris]
        else:
            messages.success(request, "Komponen dan bobot berhasil disimpan.")
            return redirect(f"{reverse('grading:component-edit')}?ta={ta.pk}")
    if ta and "baris" not in ctx:
        ada = [{"nama": c.name, "bobot": services.fmt(c.weight)} for c in ta.components.order_by("id")]
        ctx["baris"] = ada + [{"nama": "", "bobot": ""}] * max(2, 6 - len(ada))
    return render(request, "grading/component_form.html", ctx)


# ---------------- FR-09, FR-10 ----------------
_POLA_NILAI = re.compile(r"^n_(\d+)_(\d+)$")


@role_required(Role.GURU)
def grade_input(request):
    ta, ctx = _konteks(request, "nilai")
    galat, terkirim = {}, {}
    if ta and request.method == "POST":
        for kunci, raw in request.POST.items():
            m = _POLA_NILAI.match(kunci)
            if not m:
                continue
            sid, cid = int(m.group(1)), int(m.group(2))
            terkirim[(sid, cid)] = raw
            komponen = get_object_or_404(AssessmentComponent, pk=cid)
            student = get_object_or_404(Student, pk=sid)
            try:
                services.simpan_nilai(request.user, komponen, student, raw)
            except ValidationError as exc:
                galat[(sid, cid)] = exc.messages[0]
        if not galat:
            messages.success(request, "Nilai berhasil disimpan dan perubahan dicatat di riwayat.")
            return redirect(f"{reverse('grading:grade-input')}?ta={ta.pk}")
        messages.error(request, "Ada nilai yang tidak valid; periksa isian bertanda merah.")
    if ta:
        komponen = list(ta.components.order_by("id"))
        baris = []
        for m in (
            ClassMember.objects.filter(school_class=ta.school_class)
            .select_related("student__user")
            .order_by("student__user__full_name")
        ):
            sel = []
            for c in komponen:
                g = c.grades.filter(student=m.student).first()
                nilai = terkirim.get((m.student_id, c.pk), (services.fmt(g.score) if g else ""))
                sel.append(
                    {
                        "c": c,
                        "nilai": nilai,
                        "galat": galat.get((m.student_id, c.pk)),
                        "nama": f"n_{m.student_id}_{c.pk}",
                    }
                )
            baris.append({"siswa": m.student, "sel": sel, "akhir": services.nilai_akhir(ta, m.student)})
        ctx.update({"komponen": komponen, "baris": baris})
    return render(request, "grading/grade_input.html", ctx)


@role_required(Role.GURU)
def final_view(request):
    ta, ctx = _konteks(request, "rekap")
    if ta:
        ctx["rekap"] = services.rekap_kelas(ta)
    return render(request, "grading/grade_rekap.html", ctx)


# ---------------- FR-11 ----------------
@role_required(Role.GURU)
def grade_history(request):
    ta, ctx = _konteks(request, "riwayat")
    if ta:
        ctx["riwayat"] = services.riwayat_nilai(ta)[:200]
    return render(request, "grading/grade_history.html", ctx)


# ---------------- FR-12 ----------------
@role_required(Role.GURU)
def competency_assess(request):
    kelas_diampu = (
        SchoolClass.objects.filter(academic_year__is_active=True, assignments__teacher__user=request.user)
        .distinct()
        .order_by("name")
    )
    kelas = None
    if (pk := request.GET.get("kelas")) and pk.isdigit():
        kelas = get_object_or_404(kelas_diampu, pk=int(pk))
    siswa_daftar = (
        ClassMember.objects.filter(school_class=kelas)
        .select_related("student__user")
        .order_by("student__user__full_name")
        if kelas
        else []
    )
    siswa = None
    sid = request.GET.get("siswa") or request.POST.get("siswa")
    if sid and str(sid).isdigit():
        siswa = get_object_or_404(Student.objects.select_related("user"), pk=int(sid))
        if not services.kelas_siswa_diampu(request.user, siswa).exists():
            raise PermissionDenied
    terbaru = services.rubrik_terbaru(siswa) if siswa else {}
    if siswa and request.method == "POST":
        galat = 0
        for kom in Competency.objects.order_by("id"):
            r, cat = request.POST.get(f"r_{kom.pk}", "").strip(), request.POST.get(f"c_{kom.pk}", "")
            if not r:
                continue
            lama = terbaru.get(kom.pk)
            if lama and str(lama.rubric) == r and (cat.strip() == lama.note):
                continue
            try:
                services.nilai_kompetensi(request.user, siswa, kom, r, cat)
            except ValidationError as exc:
                galat += 1
                messages.error(request, f"{kom.name}: {exc.messages[0]}")
        if not galat:
            messages.success(request, "Penilaian kompetensi berhasil disimpan.")
            kid = request.POST.get("kelas", "")
            return redirect(f"{reverse('grading:competency-assess')}?kelas={kid}&siswa={siswa.pk}")
        terbaru = services.rubrik_terbaru(siswa)
    baris = [(k, terbaru.get(k.pk)) for k in Competency.objects.order_by("id")] if siswa else []
    ctx = {
        "kelas_diampu": kelas_diampu,
        "kelas": kelas,
        "siswa_daftar": siswa_daftar,
        "siswa": siswa,
        "baris": baris,
    }
    return render(request, "grading/competency_form.html", ctx)


# ---------------- FR-13 ----------------
@role_required(Role.SISWA)
def student_summary(request, student_id=None):
    try:
        own = request.user.student
    except Student.DoesNotExist:
        raise PermissionDenied from None
    if student_id is not None and student_id != own.pk:
        raise PermissionDenied  # IDOR (NFR-03)
    data = services.ringkasan_siswa(own)
    grafik = {
        "labels": list(data["mapel"].keys()),
        "lalu": [_angka(v.get("lalu")) for v in data["mapel"].values()],
        "aktif": [_angka(v.get("aktif")) for v in data["mapel"].values()],
        "label_lalu": str(data["lalu"]) if data["lalu"] else "Periode sebelumnya",
        "label_aktif": str(data["aktif"]) if data["aktif"] else "Periode aktif",
    }
    return render(
        request,
        "grading/student_summary.html",
        {"data": data, "grafik": grafik, "kosong": not (own.grades.exists() or own.competencies.exists())},
    )


def _angka(n):
    return float(n.value) if n is not None and n.complete else None
