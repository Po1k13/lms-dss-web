"""View data akademik (Admin). Covers: FR-06, FR-07, UC-04."""

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from academics import forms as f
from academics import services
from academics.models import AcademicYear, SchoolClass, Subject, TeachingAssignment
from config.permissions import role_required


@role_required("GURU")
def class_list(request):
    """Kelas yang diampu guru pada periode aktif (BR-06). Covers: FR-07 (baca), UC-04."""
    penugasan = services.kelas_diampu(request.user)
    return render(request, "academics/my_classes.html", {"penugasan": penugasan})


@role_required("ADMIN")
def year_list(request):
    ctx = {
        "periode": AcademicYear.objects.order_by("-year_label", "-semester"),
        "kelas": SchoolClass.objects.select_related("academic_year")
        .annotate(n_anggota=Count("members"))
        .order_by("-academic_year__year_label", "name"),
        "mapel": Subject.objects.order_by("code"),
        "pengampu": TeachingAssignment.objects.select_related("teacher__user", "subject", "school_class"),
        "form_periode": f.PeriodeForm(prefix="p"),
        "form_kelas": f.KelasForm(prefix="k"),
        "form_mapel": f.MapelForm(prefix="m"),
        "form_pengampu": f.PengampuForm(prefix="g"),
        "form_anggota": f.AnggotaForm(prefix="a"),
    }
    return render(request, "academics/overview.html", ctx)


def _simpan(request, form_cls, prefix, sukses):
    form = form_cls(request.POST, prefix=prefix)
    if form.is_valid():
        form.save()
        messages.success(request, sukses)
    else:
        for field, errs in form.errors.items():
            messages.error(request, f"{form.fields[field].label if field in form.fields else ''}: {errs[0]}")
    return redirect("academics:year-list")


@role_required("ADMIN")
@require_POST
def year_create(request):
    return _simpan(request, f.PeriodeForm, "p", "Periode berhasil ditambahkan.")


@role_required("ADMIN")
@require_POST
def year_activate(request, pk):
    periode = get_object_or_404(AcademicYear, pk=pk)
    try:
        if request.POST.get("aksi") == "nonaktifkan":
            services.nonaktifkan_periode(periode)
        else:
            services.aktifkan_periode(periode)
            messages.success(request, f"Periode {periode} diaktifkan.")
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    return redirect("academics:year-list")


@role_required("ADMIN")
@require_POST
def class_create(request):
    return _simpan(request, f.KelasForm, "k", "Kelas berhasil ditambahkan.")


@role_required("ADMIN")
@require_POST
def subject_create(request):
    return _simpan(request, f.MapelForm, "m", "Mapel berhasil ditambahkan.")


@role_required("ADMIN")
@require_POST
def assignment_create(request):
    return _simpan(request, f.PengampuForm, "g", "Guru pengampu berhasil ditugaskan.")


@role_required("ADMIN")
@require_POST
def member_add(request):
    form = f.AnggotaForm(request.POST, prefix="a")
    if form.is_valid():
        try:
            services.tambah_anggota(form.cleaned_data["school_class"], form.cleaned_data["student"])
            messages.success(request, "Anggota kelas ditambahkan.")
        except ValidationError as exc:
            messages.error(request, exc.messages[0])
    else:
        messages.error(request, "Data anggota tidak valid atau siswa sudah menjadi anggota kelas ini.")
    return redirect("academics:year-list")
