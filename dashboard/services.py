"""Agregasi dashboard per role (FR-30, FR-31, FR-32; UC-17).

Seluruh angka dihitung dari data sistem lewat service app lain. Data kosong tidak pernah menjadi nol:
nilai akhir berstatus "belum lengkap" tidak ikut rata-rata (BR-09, BR-29), dan kuesioner yang belum diisi
tidak ikut distribusi minat.
"""

from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from academics import services as akademik
from academics.models import ClassMember, SchoolClass
from accounts.models import Student, Teacher
from audit.models import AuditLog, EventType
from competitions import services as kompetisi
from competitions.models import Competition, CompetitionStatus
from grading import services as penilaian
from grading.models import Competency
from profiles import services as profil
from profiles.models import AchievementStatus
from recommendations import services as rekomendasi

URUT_STATUS_VALIDASI = (
    ("SETUJUI", "Disetujui"),
    ("TOLAK", "Ditolak"),
    ("TINJAU_ULANG", "Tinjau ulang"),
    ("BELUM", "Belum divalidasi"),
)


def _rata(daftar: list[Decimal]) -> Decimal | None:
    return sum(daftar, Decimal(0)) / len(daftar) if daftar else None


def _fmt(d: Decimal | None) -> str:
    return "–" if d is None else f"{d.quantize(Decimal('0.1'))}".replace(".", ",")


# ---------------- FR-30 Admin ----------------
def distribusi_minat() -> list[dict]:
    """Jumlah siswa per kategori berminat tertinggi (versi terbaru); seri dihitung di tiap kategori."""
    kategori = profil.daftar_kategori()
    hitung = {k.pk: 0 for k in kategori}
    minat = profil.minat_terbaru_massal(list(Student.objects.values_list("pk", flat=True)))
    for skor in minat.values():
        tertinggi = max(skor.values())
        for kid, nilai in skor.items():
            if nilai == tertinggi:
                hitung[kid] += 1
    daftar = [{"nama": k.name, "jumlah": hitung[k.pk]} for k in kategori]
    return sorted(daftar, key=lambda d: (-d["jumlah"], d["nama"]))


def kandidat_per_kompetisi() -> list[dict]:
    """Per kompetisi: status validasi kandidat berperingkat pada run terbaru (None bila belum ada run)."""
    hasil = []
    for c in kompetisi.daftar_kompetisi():
        run = rekomendasi.run_terbaru(c)
        hasil.append({"c": c, "run": run, "validasi": rekomendasi.hitung_validasi(run) if run else None})
    return hasil


def ringkasan_admin() -> dict:
    tahun = akademik.periode_aktif()
    per_kompetisi = kandidat_per_kompetisi()
    disetujui = sum(b["validasi"]["SETUJUI"] for b in per_kompetisi if b["validasi"])
    minat = distribusi_minat()
    perlu = []
    for c in kompetisi.daftar_kompetisi():
        total = sum((k.weight for k in kompetisi.kriteria_kompetisi(c)), Decimal(0))
        if total != 100:
            perlu.append(
                {
                    "teks": f"Lengkapi bobot {c.name}",
                    "detail": f"Total bobot kriteria saat ini {total:.0f} dari 100",
                    "url_nama": "competitions:criteria-edit",
                    "args": [c.pk],
                    "aksi": "Buka",
                }
            )
    kemarin = timezone.now() - timedelta(hours=24)
    ditolak = AuditLog.objects.filter(event_type=EventType.ACCESS_DENIED, created_at__gte=kemarin).count()
    if ditolak:
        perlu.append(
            {
                "teks": "Tinjau audit log",
                "detail": f"{ditolak} akses ditolak dalam 24 jam terakhir",
                "url_nama": "audit:log-list",
                "args": [],
                "aksi": "Lihat",
            }
        )
    return {
        "periode": tahun,
        "total_siswa": Student.objects.count(),
        "total_guru": Teacher.objects.count(),
        "total_kelas": SchoolClass.objects.filter(academic_year__is_active=True).count(),
        "kompetisi_dibuka": Competition.objects.filter(status=CompetitionStatus.DIBUKA).count(),
        "total_kompetisi": Competition.objects.count(),
        "disetujui": disetujui,
        "minat": minat,
        "minat_ada": any(m["jumlah"] for m in minat),
        "per_kompetisi": per_kompetisi,
        "ada_run": any(b["run"] for b in per_kompetisi),
        "perlu_tindakan": perlu,
    }


# ---------------- FR-31 Guru ----------------
def ringkasan_guru(user) -> dict:
    penugasan = list(akademik.kelas_diampu(user).select_related("school_class", "subject"))
    kelas = sorted({ta.school_class for ta in penugasan}, key=lambda k: k.name)
    siswa_ids = list(akademik.siswa_diampu_qs(user).values_list("pk", flat=True))
    rata_nilai, belum_lengkap = [], {}
    for ta in penugasan:
        rekap = penilaian.rekap_kelas(ta)
        lengkap = [n.value for _, n in rekap if n.complete]
        rata = _rata(lengkap)
        rata_nilai.append(
            {
                "kelas": ta.school_class.name,
                "mapel": ta.subject.name,
                "rata": rata,
                "rata_teks": _fmt(rata),
                "lengkap": len(lengkap),
                "total": len(rekap),
            }
        )
        belum = len(rekap) - len(lengkap)
        if belum:
            belum_lengkap[(ta.school_class.name, ta.subject.name)] = (belum, ta.pk)
    # rata-rata kompetensi per kelas (rubrik terbaru; yang kosong tidak dihitung)
    kompetensi = list(Competency.objects.order_by("id"))
    grafik = {}
    for k in kelas:
        ids = list(ClassMember.objects.filter(school_class=k).values_list("student_id", flat=True))
        rubrik = penilaian.rubrik_terbaru_massal(ids, [c.pk for c in kompetensi])
        baris = []
        for c in kompetensi:
            r = _rata([Decimal(rubrik[(s, c.pk)]) for s in ids if (s, c.pk) in rubrik])
            baris.append({"nama": c.name, "rata": None if r is None else float(r.quantize(Decimal("0.01")))})
        grafik[k.name] = sorted(baris, key=lambda b: (b["rata"] is None, -(b["rata"] or 0), b["nama"]))
    menunggu_validasi = []
    for c in kompetisi.kompetisi_dibina(user):
        run = rekomendasi.run_terbaru(c)
        if run:
            n = rekomendasi.hitung_validasi(run)["BELUM"]
            if n:
                menunggu_validasi.append({"c": c, "jumlah": n})
    prestasi_menunggu = profil.prestasi_untuk_guru(user, AchievementStatus.MENUNGGU).count()
    perlu = []
    for b in menunggu_validasi:
        perlu.append(
            {
                "teks": f"Validasi {b['jumlah']} kandidat",
                "detail": f"{b['c'].name}: belum divalidasi",
                "url_nama": "recommendations:candidate-list",
                "query": f"?kompetisi={b['c'].pk}",
                "aksi": "Tinjau",
            }
        )
    if prestasi_menunggu:
        perlu.append(
            {
                "teks": f"Verifikasi {prestasi_menunggu} prestasi siswa",
                "detail": "Menunggu verifikasi di kelas yang diampu",
                "url_nama": "profiles:achievement-verify",
                "query": "",
                "aksi": "Buka",
            }
        )
    for (nama_kelas, mapel), (n, ta_pk) in sorted(belum_lengkap.items()):
        perlu.append(
            {
                "teks": f"Lengkapi nilai {mapel} kelas {nama_kelas}",
                "detail": f'{n} siswa berstatus "belum lengkap"',
                "url_nama": "grading:grade-input",
                "query": f"?ta={ta_pk}",
                "aksi": "Isi nilai",
            }
        )
    return {
        "kelas": kelas,
        "jumlah_siswa": len(siswa_ids),
        "rata_nilai": rata_nilai,
        "grafik_kompetensi": grafik,
        "menunggu_validasi": sum(b["jumlah"] for b in menunggu_validasi),
        "prestasi_menunggu": prestasi_menunggu,
        "perlu_tindakan": perlu,
        "pembina": kompetisi.kompetisi_dibina(user).exists(),
    }


# ---------------- FR-32 Siswa ----------------
def ringkasan_siswa_dashboard(student) -> dict:
    """Hanya data milik `student` (BR-12, NFR-03)."""
    data = penilaian.ringkasan_siswa(student)
    minat = profil.minat_terbaru(student)
    nama_kategori = {k.pk: k.name for k in profil.daftar_kategori()}
    ringkasan_minat = []
    if minat:
        ringkasan_minat = sorted(
            ((nama_kategori[kid], skor) for kid, skor in minat[1].items()), key=lambda t: (-t[1], t[0])
        )
    prestasi = list(profil.daftar_prestasi(student))
    menunggu = sum(1 for a in prestasi if a.status == AchievementStatus.MENUNGGU)
    rubrik = [(c.name, sc.rubric if sc else None) for c, sc in data["rubrik"]]
    nilai_aktif = {
        nama: float(v["aktif"].value)
        for nama, v in data["mapel"].items()
        if v.get("aktif") and v["aktif"].complete
    }
    perlu = []
    if minat is None:
        perlu.append(
            {
                "teks": "Isi kuesioner minat",
                "detail": "Minat Anda belum dipertimbangkan dalam rekomendasi",
                "url_nama": "profiles:interest-fill",
                "aksi": "Isi",
            }
        )
    else:
        hari = (timezone.now() - minat[2]).days
        if hari >= 90:
            perlu.append(
                {
                    "teks": "Perbarui kuesioner minat",
                    "detail": f"Versi terakhir diisi {hari} hari lalu (versi {minat[0]})",
                    "url_nama": "profiles:interest-fill",
                    "aksi": "Perbarui",
                }
            )
    if menunggu:
        perlu.append(
            {
                "teks": f"{menunggu} prestasi menunggu verifikasi",
                "detail": "Akan dihitung setelah diverifikasi guru",
                "url_nama": "profiles:achievement-create",
                "aksi": "Lihat",
            }
        )
    return {
        "mapel": data["mapel"],
        "periode": data["aktif"],
        "nilai_aktif": nilai_aktif,
        "rubrik": rubrik,
        "ada_rubrik": any(r is not None for _, r in rubrik),
        "minat": ringkasan_minat,
        "minat_versi": minat[0] if minat else None,
        "prestasi": prestasi,
        "hasil": rekomendasi.hasil_untuk_siswa(student),
        "perlu_tindakan": perlu,
    }
