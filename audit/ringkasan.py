"""Mengubah isi `before`/`after` audit menjadi kalimat yang bisa dibaca Admin. Covers: FR-34, UC-19.

Hanya untuk tampilan; data audit yang tersimpan tidak diubah.
"""

from academics.models import Subject
from competitions.models import Competition
from grading.models import Competency
from profiles.models import InterestCategory
from recommendations.models import Decision

_LABEL = {"score": "Nilai", "rubric": "Rubrik", "reason": "Alasan", "decision": "Keputusan"}
_KRITERIA = {
    "C1": "C1 Nilai mapel terkait",
    "C2": "C2 Kompetensi terkait",
    "C3": "C3 Minat bidang",
    "C4": "C4 Prestasi terverifikasi",
}


def daftar_nama() -> dict:
    """Peta id -> nama, dibaca sekali per halaman."""
    return {
        "mapel": dict(Subject.objects.values_list("pk", "name")),
        "kompetensi": dict(Competency.objects.values_list("pk", "name")),
        "bidang": dict(InterestCategory.objects.values_list("pk", "name")),
        "kompetisi": dict(Competition.objects.values_list("pk", "name")),
    }


def _nama(peta, pk):
    return peta.get(pk, f"#{pk}")


def _syarat(s, nama):
    tipe, minimum = s.get("req_type"), s.get("min_value")
    if tipe == "GRADE_LEVEL":
        return f"Jenjang kelas {' atau '.join(s.get('grade_levels') or [])}"
    if tipe == "MIN_SUBJECT_SCORE":
        return f"Nilai akhir {_nama(nama['mapel'], s.get('subject_id'))} minimal {minimum}"
    if tipe == "MIN_COMPETENCY":
        return f"Rubrik {_nama(nama['kompetensi'], s.get('competency_id'))} minimal {minimum}"
    return f"Prestasi bidang {_nama(nama['bidang'], s.get('category_id'))} minimal tingkat {minimum}"


def _kriteria(k, nama):
    terkait = [_nama(nama["mapel"], i) for i in k.get("related_subject_ids") or []]
    terkait += [_nama(nama["kompetensi"], i) for i in k.get("related_competency_ids") or []]
    teks = f"{_KRITERIA.get(k.get('code'), k.get('code'))}: bobot {k.get('weight')}"
    return f"{teks} ({', '.join(terkait)})" if terkait else teks


def ringkas(isi, nama) -> list[str]:
    """Daftar baris teks; kosong bila tidak ada data."""
    if isi is None:
        return []
    if isinstance(isi, list):
        if not isi:
            return ["belum ada"]
        return [
            _syarat(x, nama) if "req_type" in x else _kriteria(x, nama) if "code" in x else str(x)
            for x in isi
        ]
    if not isinstance(isi, dict):
        return [str(isi)]
    if "candidates" in isi:
        return [
            f"{_nama(nama['kompetisi'], isi.get('competition_id'))}: {isi['candidates']} siswa diproses, "
            f"{isi.get('scored')} mendapat skor"
        ]
    baris = []
    for kunci, v in isi.items():
        if kunci == "decision":
            v = dict(Decision.choices).get(v, v)
        baris.append(f"{_LABEL.get(kunci, kunci)}: {'–' if v in (None, '') else v}")
    return baris
