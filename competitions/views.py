"""View kompetisi, syarat, dan bobot (khusus Admin). Covers: FR-17..FR-19, UC-12."""

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from academics.models import Subject
from accounts.models import Role
from competitions import services
from competitions.models import Competition, CompetitionStatus
from config.permissions import role_required
from grading.models import Competency
from profiles.models import InterestCategory

TINGKAT = [
    (1, "1 — Sekolah"),
    (2, "2 — Kab/kota"),
    (3, "3 — Provinsi"),
    (4, "4 — Nasional"),
    (5, "5 — Internasional"),
]


NAMA_KRITERIA = {
    "C1": "C1 Nilai mapel terkait",
    "C2": "C2 Kompetensi terkait",
    "C3": "C3 Minat bidang",
    "C4": "C4 Prestasi terverifikasi",
}


def _tabs(aktif, c=None):
    isi = [("daftar", "Daftar", reverse("competitions:competition-edit"))]
    if c is None:
        isi.append(("data", "Kompetisi baru", reverse("competitions:competition-create")))
    else:
        isi += [
            ("data", "Data kompetisi", reverse("competitions:competition-edit", args=[c.pk])),
            ("syarat", "Syarat wajib", reverse("competitions:requirement-edit", args=[c.pk])),
            ("kriteria", "Kriteria dan bobot", reverse("competitions:criteria-edit", args=[c.pk])),
        ]
    return [{"label": label, "url": url, "active": key == aktif} for key, label, url in isi]


def _galat(exc: ValidationError) -> dict:
    galat = {k: v[0] for k, v in exc.message_dict.items()}
    if "__all__" in galat:  # nama berawalan garis bawah tidak dapat dipakai di template
        galat["umum"] = galat.pop("__all__")
    return galat


# ---------------- FR-17 ----------------
@role_required(Role.ADMIN)
def competition_edit(request, pk=None):
    """Tanpa pk: daftar kompetisi. Dengan pk: form data kompetisi."""
    if pk is None:
        return render(
            request,
            "competitions/list.html",
            {"daftar": services.daftar_kompetisi(), "tabs": _tabs("daftar")},
        )
    c = get_object_or_404(Competition.objects.select_related("category", "coach__user"), pk=pk)
    return _form(request, c)


@role_required(Role.ADMIN)
def competition_create(request):
    return _form(request, None)


def _form(request, c):
    galat, isian = {}, {}
    if request.method == "POST":
        isian = request.POST.dict()
        try:
            obj = services.simpan_kompetisi(isian, c)
        except ValidationError as exc:
            galat = _galat(exc)
            messages.error(request, "Kompetisi belum tersimpan. Periksa isian yang ditandai.")
        else:
            messages.success(request, "Kompetisi berhasil disimpan.")
            return redirect("competitions:competition-edit", pk=obj.pk)
    elif c is not None:
        isian = {
            "name": c.name,
            "organizer": c.organizer,
            "category": str(c.category_id),
            "level": str(c.level),
            "coach": str(c.coach_id),
            "quota": str(c.quota),
            "status": c.status,
            "url": c.url,
        }
        for f in ("registration_start", "registration_end", "event_start", "event_end"):
            isian[f] = getattr(c, f).isoformat() if getattr(c, f) else ""
    else:
        isian = {"level": "2", "quota": "3", "status": CompetitionStatus.DIRENCANAKAN}
    return render(
        request,
        "competitions/form.html",
        {
            "c": c,
            "isian": isian,
            "galat": galat,
            "kategori": InterestCategory.objects.order_by("id"),
            "guru": services.daftar_guru(),
            "status_pilihan": CompetitionStatus.choices,
            "tingkat": TINGKAT,
            "tabs": _tabs("data", c),
        },
    )


# ---------------- FR-18 ----------------
_PREFIKS = {
    "MIN_SUBJECT_SCORE": "subject",
    "MIN_COMPETENCY": "competency",
    "MIN_ACHIEVEMENT_LEVEL": "category",
}


def _nilai_syarat(c, post=None):
    """Struktur isian form syarat dari POST (bila ada) atau data tersimpan."""
    hasil = {t: {"use": False, "ref": "", "min": ""} for t in _PREFIKS}
    hasil["GRADE_LEVEL"] = {"use": False, "levels": []}
    if post is not None:
        hasil["GRADE_LEVEL"] = {
            "use": bool(post.get("use_GRADE_LEVEL")),
            "levels": post.getlist("grade_levels"),
        }
        for t, prefiks in _PREFIKS.items():
            hasil[t] = {
                "use": bool(post.get(f"use_{t}")),
                "ref": post.get(f"{prefiks}_{t}", ""),
                "min": post.get(f"min_{t}", ""),
            }
        return hasil
    for r in c.requirements.all():
        if r.req_type == "GRADE_LEVEL":
            hasil["GRADE_LEVEL"] = {"use": True, "levels": r.grade_levels}
        else:
            ref = r.subject_id or r.competency_id or r.category_id
            hasil[r.req_type] = {"use": True, "ref": str(ref), "min": services.polos(r.min_value)}
    return hasil


@role_required(Role.ADMIN)
def requirement_edit(request, pk):
    c = get_object_or_404(Competition.objects.select_related("category"), pk=pk)
    galat = {}
    post = request.POST if request.method == "POST" else None
    if post is not None:
        try:
            services.simpan_syarat(request.user, c, post)
        except ValidationError as exc:
            galat = _galat(exc)
            messages.error(request, "Syarat belum tersimpan. Periksa isian yang ditandai.")
        else:
            messages.success(request, "Syarat wajib tersimpan; perubahan tercatat di audit log.")
            return redirect("competitions:requirement-edit", pk=c.pk)
    return render(
        request,
        "competitions/requirements.html",
        {
            "c": c,
            "nilai": _nilai_syarat(c, post),
            "galat": galat,
            "jenjang": services.JENJANG,
            "mapel": Subject.objects.order_by("name"),
            "kompetensi": Competency.objects.order_by("id"),
            "kategori": InterestCategory.objects.order_by("id"),
            "tabs": _tabs("syarat", c),
        },
    )


# ---------------- FR-19 ----------------
def _nilai_kriteria(c, post=None, pakai_template=False):
    kode = services.KODE_KRITERIA
    if post is not None:
        return [
            {
                "kode": k,
                "nama": NAMA_KRITERIA[k],
                "use": bool(post.get(f"use_{k}")),
                "weight": post.get(f"weight_{k}", ""),
                "subjects": [int(v) for v in post.getlist("subjects_C1") if v.isdigit()] if k == "C1" else [],
                "competencies": [int(v) for v in post.getlist("competencies_C2") if v.isdigit()]
                if k == "C2"
                else [],
            }
            for k in kode
        ]
    sumber = services.template_untuk(c) if pakai_template else services.kriteria_tersimpan(c)
    return [
        {
            "kode": k,
            "nama": NAMA_KRITERIA[k],
            "use": k in sumber,
            "weight": sumber[k]["weight"] if k in sumber else "",
            "subjects": sumber[k]["subjects"] if k in sumber else [],
            "competencies": sumber[k]["competencies"] if k in sumber else [],
        }
        for k in kode
    ]


@role_required(Role.ADMIN)
def criteria_edit(request, pk):
    c = get_object_or_404(Competition.objects.select_related("category"), pk=pk)
    galat = {}
    post = request.POST if request.method == "POST" else None
    if post is not None:
        try:
            services.simpan_kriteria(request.user, c, post)
        except ValidationError as exc:
            galat = _galat(exc)
            messages.error(request, "Kriteria belum tersimpan. Periksa isian yang ditandai.")
        else:
            messages.success(request, "Kriteria dan bobot tersimpan; perubahan tercatat di audit log.")
            return redirect("competitions:criteria-edit", pk=c.pk)
    pakai_template = post is None and (request.GET.get("template") == "1" or not c.criteria.exists())
    return render(
        request,
        "competitions/criteria.html",
        {
            "c": c,
            "baris": _nilai_kriteria(c, post, pakai_template),
            "dari_template": pakai_template,
            "galat": galat,
            "mapel": Subject.objects.order_by("name"),
            "kompetensi": Competency.objects.order_by("id"),
            "nama": NAMA_KRITERIA,
            "tabs": _tabs("kriteria", c),
        },
    )
