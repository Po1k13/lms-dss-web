"""Engine SPK: fungsi murni tanpa ORM (Keputusan-Proyek.md §4; SRS Bab 8). Covers: FR-20..FR-23.

Dua tahap tanpa machine learning: (1) filter syarat wajib berbasis aturan, (2) Simple Additive Weighting
dengan normalisasi skala tetap (C1 /100, C2 /4, C3 /5, C4 /5) yang sengaja menyimpang dari SAW buku teks
(SRS 8.9). Skor disebut "skor kecocokan berdasarkan kriteria", bukan probabilitas menang.

Aturan data kosong: kriteria tanpa data dikeluarkan dari skor dan bobotnya diredistribusi; C4 tanpa prestasi
terverifikasi bernilai 0 (data diketahui), bukan kosong; prestasi menunggu verifikasi tidak dihitung dan
ditandai. Atribut demografis tidak pernah menjadi masukan (BR-32).

Modul ini tidak mengimpor Django; masukan dan keluarannya berupa dataclass dan tipe dasar sehingga mudah
diuji terhadap oracle `docs/oracle-saw.xlsx`.
"""

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

SKALA = {"C1": 100, "C2": 4, "C3": 5, "C4": 5}
NAMA_KRITERIA = {
    "C1": "Nilai mapel terkait",
    "C2": "Kompetensi terkait",
    "C3": "Minat bidang",
    "C4": "Prestasi terverifikasi",
}
PETUNJUK_KOSONG = {
    "C1": "Lengkapi nilai akhir mapel terkait.",
    "C2": "Lengkapi penilaian kompetensi.",
    "C3": "Isi kuesioner minat untuk melengkapinya.",
    "C4": "",
}
MEMENUHI = "MEMENUHI"
TIDAK_MEMENUHI = "TIDAK_MEMENUHI"
PERLU_DILENGKAPI = "PERLU_DILENGKAPI"
DATA_TIDAK_CUKUP = "DATA_TIDAK_CUKUP"
SYARAT = ("GRADE_LEVEL", "MIN_SUBJECT_SCORE", "MIN_COMPETENCY", "MIN_ACHIEVEMENT_LEVEL")

_EMPAT = Decimal("0.0001")
_SATU = Decimal("0.1")


# ---------------- masukan dan keluaran ----------------
@dataclass(frozen=True)
class Requirement:
    req_type: str
    subject_id: int | None = None
    competency_id: int | None = None
    category_id: int | None = None
    grade_levels: tuple | None = None
    min_value: Decimal | None = None
    label: str = ""


@dataclass(frozen=True)
class Criterion:
    code: str
    weight: Decimal
    related_subject_ids: tuple = ()
    related_competency_ids: tuple = ()


@dataclass(frozen=True)
class Params:
    quota: int
    completeness_threshold: Decimal = Decimal(70)
    suggestion_threshold: Decimal = Decimal("0.6")


@dataclass
class StudentFacts:
    """Data satu siswa yang sudah dikumpulkan service (None = data kosong, bukan nol)."""

    student_id: int
    name: str
    grade_level: str
    subject_scores: dict = field(default_factory=dict)  # id mapel -> nilai akhir (None bila belum lengkap)
    rubrics: dict = field(
        default_factory=dict
    )  # id kompetensi -> rubrik terbaru 1-4 (None bila belum dinilai)
    interest: dict = field(
        default_factory=dict
    )  # id kategori -> skor Likert versi terbaru (None bila kosong)
    achievement_levels: dict = field(default_factory=dict)  # id kategori -> tingkat tertinggi terverifikasi
    pending_achievements: dict = field(default_factory=dict)  # id kategori -> jumlah prestasi menunggu


@dataclass
class DetailResult:
    code: str
    weight: Decimal
    raw: Decimal | None
    normalized: Decimal | None
    contribution: Decimal | None
    missing: bool
    note: str = ""


@dataclass
class CandidateResult:
    student_id: int
    name: str
    status: str
    completeness: Decimal | None = None
    score: Decimal | None = None
    rank: int | None = None
    in_quota: bool = False
    failed_requirements: list = field(default_factory=list)
    missing_data: list = field(default_factory=list)
    supporting_factors: list = field(default_factory=list)
    suggestions: list = field(default_factory=list)
    details: list = field(default_factory=list)


# ---------------- utilitas ----------------
def bulatkan_skor(x: Decimal) -> Decimal:
    """Pembulatan setengah ke atas, 1 desimal (TM-09): 64,875 -> 64,9."""
    return Decimal(x).quantize(_SATU, rounding=ROUND_HALF_UP)


def polos(d) -> str:
    """Desimal tanpa notasi ilmiah dan tanpa nol di belakang (80.00 -> '80')."""
    return format(Decimal(d).normalize(), "f")


def _koma(d) -> str:
    return polos(d).replace(".", ",")


def _q(d: Decimal) -> Decimal:
    return d.quantize(_EMPAT, rounding=ROUND_HALF_UP)


# ---------------- validasi konfigurasi ----------------
def validasi_kriteria(kriteria: list[Criterion]) -> None:
    """Total bobot tepat 100, kode C1..C4 unik, bobot positif (BR-18). Melempar ValueError."""
    if not kriteria:
        raise ValueError("Tetapkan minimal satu kriteria.")
    kode = [k.code for k in kriteria]
    if any(k not in SKALA for k in kode):
        raise ValueError("Kode kriteria harus C1, C2, C3, atau C4.")
    if len(set(kode)) != len(kode):
        raise ValueError("Kode kriteria duplikat.")
    if any(k.weight <= 0 for k in kriteria):
        raise ValueError("Bobot tiap kriteria harus lebih dari 0.")
    total = sum((k.weight for k in kriteria), Decimal(0))
    if total != 100:
        selisih = Decimal(100) - total
        arah = "kurang" if selisih > 0 else "lebih"
        raise ValueError(f"Total bobot harus 100 (saat ini {polos(total)}; {arah} {polos(abs(selisih))}).")


def snapshot(syarat, kriteria, params: Params) -> dict:
    """Salinan syarat, bobot, dan parameter untuk disimpan pada run (FR-20, NFR-12)."""
    return {
        "requirements": [
            {
                "req_type": r.req_type,
                "subject_id": r.subject_id,
                "competency_id": r.competency_id,
                "category_id": r.category_id,
                "grade_levels": list(r.grade_levels) if r.grade_levels is not None else None,
                "min_value": polos(r.min_value) if r.min_value is not None else None,
                "label": r.label,
            }
            for r in syarat
        ],
        "criteria": [
            {
                "code": k.code,
                "weight": polos(k.weight),
                "related_subject_ids": list(k.related_subject_ids),
                "related_competency_ids": list(k.related_competency_ids),
            }
            for k in sorted(kriteria, key=lambda k: k.code)
        ],
        "params": {
            "completeness_threshold": polos(params.completeness_threshold),
            "suggestion_threshold": polos(params.suggestion_threshold),
            "quota": params.quota,
            "scales": dict(SKALA),
        },
    }


# ---------------- tahap 1: filter syarat ----------------
def _cek_syarat(syarat: list[Requirement], s: StudentFacts):
    gagal, kosong = [], []
    for r in syarat:
        label = r.label or r.req_type
        if r.req_type == "GRADE_LEVEL":
            if s.grade_level not in (r.grade_levels or ()):
                gagal.append(
                    {
                        "req_type": r.req_type,
                        "label": label,
                        "actual": s.grade_level,
                        "required": ", ".join(r.grade_levels or ()),
                    }
                )
            continue
        if r.req_type == "MIN_SUBJECT_SCORE":
            aktual = s.subject_scores.get(r.subject_id)
        elif r.req_type == "MIN_COMPETENCY":
            aktual = s.rubrics.get(r.competency_id)
        elif r.req_type == "MIN_ACHIEVEMENT_LEVEL":
            aktual = s.achievement_levels.get(r.category_id, 0)  # tanpa prestasi = 0 (TM-14), bukan kosong
        else:
            raise ValueError(f"Tipe syarat tidak dikenal: {r.req_type}")
        if aktual is None:
            kosong.append({"req_type": r.req_type, "label": label, "text": f"{label}: data belum ada."})
        elif Decimal(aktual) < r.min_value:
            gagal.append(
                {
                    "req_type": r.req_type,
                    "label": label,
                    "actual": polos(aktual),
                    "required": polos(r.min_value),
                }
            )
    return gagal, kosong


# ---------------- tahap 2: nilai mentah kriteria ----------------
def _nilai_mentah(k: Criterion, s: StudentFacts, category_id):
    """(nilai mentah | None, catatan)."""
    if k.code == "C1":
        if not k.related_subject_ids:
            return None, ""
        nilai = [s.subject_scores.get(m) for m in k.related_subject_ids]
        if any(v is None for v in nilai):  # TM-11: satu mapel belum lengkap -> C1 kosong
            return None, ""
        return sum((Decimal(v) for v in nilai), Decimal(0)) / len(nilai), ""
    if k.code == "C2":
        rubrik = [s.rubrics.get(c) for c in k.related_competency_ids]
        ada = [Decimal(v) for v in rubrik if v is not None]
        return (sum(ada, Decimal(0)) / len(ada) if ada else None), ""
    if k.code == "C3":
        v = s.interest.get(category_id)
        return (None if v is None else Decimal(v)), ""
    tingkat = Decimal(s.achievement_levels.get(category_id, 0))  # C4: tanpa prestasi = 0, bukan kosong
    menunggu = s.pending_achievements.get(category_id, 0)
    catatan = f"{menunggu} prestasi menunggu verifikasi tidak dihitung." if menunggu else ""
    return tingkat, catatan


def _hitung_saw(kriteria, s: StudentFacts, category_id, params: Params) -> CandidateResult:
    total_bobot = sum((k.weight for k in kriteria), Decimal(0))
    detail, hadir_bobot, jumlah_wr = [], Decimal(0), Decimal(0)
    exact = {}
    for k in sorted(kriteria, key=lambda k: k.code):
        x, catatan = _nilai_mentah(k, s, category_id)
        if x is None:
            detail.append(DetailResult(k.code, k.weight, None, None, None, True, catatan))
            continue
        r = x / SKALA[k.code]
        wr = k.weight * r
        hadir_bobot += k.weight
        jumlah_wr += wr
        exact[k.code] = (x, r, wr)
        detail.append(DetailResult(k.code, k.weight, _q(x), _q(r), _q(wr), False, catatan))
    hasil = CandidateResult(s.student_id, s.name, MEMENUHI, details=detail)
    hasil.completeness = hadir_bobot / total_bobot * 100
    hasil.missing_data = [
        {
            "criterion": d.code,
            "text": f"{NAMA_KRITERIA[d.code]}: data belum ada. {PETUNJUK_KOSONG[d.code]}".strip(),
        }
        for d in detail
        if d.missing
    ]
    if hasil.completeness < params.completeness_threshold:
        hasil.status = DATA_TIDAK_CUKUP
        return hasil
    hasil.score = bulatkan_skor(jumlah_wr / hadir_bobot * 100)
    # penjelasan (FR-23): dua faktor pendukung terbesar dan saran untuk r < ambang
    urut = sorted((d for d in detail if not d.missing), key=lambda d: (-exact[d.code][2], d.code))
    hasil.supporting_factors = [
        {"criterion": d.code, "name": NAMA_KRITERIA[d.code], "contribution": polos(d.contribution)}
        for d in urut[:2]
    ]
    for d in detail:
        if d.missing:
            continue
        x, r, _ = exact[d.code]
        if r < params.suggestion_threshold:
            minimal = params.suggestion_threshold * SKALA[d.code]
            hasil.suggestions.append(
                {
                    "criterion": d.code,
                    "text": (
                        f"Tingkatkan {NAMA_KRITERIA[d.code]} "
                        f"(saat ini {_koma(_q(x))}, minimal {_koma(minimal)})"
                    ),
                }
            )
    return hasil


# ---------------- run ----------------
def jalankan(category_id, syarat, kriteria, siswa, params: Params) -> list[CandidateResult]:
    """Jalankan dua tahap untuk semua siswa; kembalikan hasil dengan peringkat dan kuota terisi."""
    validasi_kriteria(list(kriteria))
    hasil = []
    for s in siswa:
        gagal, kosong = _cek_syarat(syarat, s)
        if gagal:  # TIDAK_MEMENUHI didahulukan atas PERLU_DILENGKAPI (TM-15)
            hasil.append(CandidateResult(s.student_id, s.name, TIDAK_MEMENUHI, failed_requirements=gagal))
        elif kosong:
            hasil.append(CandidateResult(s.student_id, s.name, PERLU_DILENGKAPI, missing_data=kosong))
        else:
            hasil.append(_hitung_saw(kriteria, s, category_id, params))
    berskor = [r for r in hasil if r.score is not None]

    def c1(r):
        d = next((d for d in r.details if d.code == "C1" and not d.missing), None)
        return d.raw if d else Decimal(-1)

    berskor.sort(key=lambda r: (-r.score, -r.completeness, -c1(r), r.name.casefold()))
    for i, r in enumerate(berskor, start=1):
        r.rank = i
        r.in_quota = i <= params.quota
    return hasil
