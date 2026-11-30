#!/usr/bin/env python3
"""Pemeriksa traceability (Keputusan-Proyek.md §1f). Dipakai CI; gagal (kode keluar 1) bila:

1. kolom `docs/traceability.csv` tidak persis `FR,prioritas,UC,US,tabel,route,TC,status`;
2. ada FR Must tanpa minimal 1 UC, 1 US, 1 tabel, 1 route, atau 1 TC;
3. ada ID, tabel, atau route yang tidak valid atau tidak terdaftar;
4. tes merujuk ID (TC pada nama tes `test_tc_NNN_*`, FR/UC pada docstring `Covers: ...`) yang
   tidak ada di CSV;
5. model memakai `db_table` di luar 24 tabel terkunci.

Nilai ganda dalam satu sel dipisah titik koma. Hanya memakai pustaka standar.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

HEADER = ["FR", "prioritas", "UC", "US", "tabel", "route", "TC", "status"]
TABEL_TERKUNCI = {
    "users",
    "students",
    "teachers",
    "academic_years",
    "classes",
    "subjects",
    "teaching_assignments",
    "class_members",
    "assessment_components",
    "grades",
    "competencies",
    "student_competencies",
    "interest_categories",
    "student_interests",
    "achievements",
    "competitions",
    "competition_requirements",
    "competition_criteria",
    "recommendation_runs",
    "recommendations",
    "recommendation_details",
    "recommendation_reviews",
    "notifications",
    "audit_logs",
}
APPS = {
    "accounts",
    "academics",
    "grading",
    "profiles",
    "competitions",
    "recommendations",
    "dashboard",
    "notifications",
    "audit",
}
POLA = {
    "FR": re.compile(r"^FR-\d{2}$"),
    "UC": re.compile(r"^UC-\d{2}$"),
    "US": re.compile(r"^US-\d{2}$"),
    "TC": re.compile(r"^TC-\d{3}$"),
}
ROUTE = re.compile(r"^(?P<app>[a-z]+):[a-z]+-[a-z]+$")
STATUS_VALID = {"rencana", "lulus", "gagal"}


def pisah(sel: str) -> list[str]:
    return [x.strip() for x in sel.split(";") if x.strip()]


def baca_csv(path: Path) -> tuple[list[dict], list[str]]:
    errors: list[str] = []
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != HEADER:
            errors.append(f"Kolom CSV harus {','.join(HEADER)}, ditemukan {reader.fieldnames}")
            return [], errors
        rows = list(reader)
    return rows, errors


def periksa_csv(rows: list[dict]) -> list[str]:
    errors: list[str] = []
    seen = set()
    for r in rows:
        fr = r["FR"]
        if not POLA["FR"].match(fr):
            errors.append(f"{fr}: format ID FR tidak valid")
        if fr in seen:
            errors.append(f"{fr}: baris ganda")
        seen.add(fr)
        if r["prioritas"] not in {"Must", "Should"}:
            errors.append(f"{fr}: prioritas tidak valid ({r['prioritas']})")
        if r["status"] not in STATUS_VALID:
            errors.append(f"{fr}: status tidak valid ({r['status']})")
        for kolom, kunci in (("UC", "UC"), ("US", "US"), ("TC", "TC")):
            for nilai in pisah(r[kolom]):
                if not POLA[kunci].match(nilai):
                    errors.append(f"{fr}: ID {kunci} tidak valid ({nilai})")
        for t in pisah(r["tabel"]):
            if t not in TABEL_TERKUNCI:
                errors.append(f"{fr}: tabel tidak terdaftar ({t})")
        for rt in pisah(r["route"]):
            m = ROUTE.match(rt)
            if not m or m.group("app") not in APPS:
                errors.append(f"{fr}: route tidak sesuai konvensi <app>:<resource>-<aksi> ({rt})")
        if r["prioritas"] == "Must":
            for kolom in ("UC", "US", "tabel", "route", "TC"):
                if not pisah(r[kolom]):
                    errors.append(f"{fr}: FR Must tanpa {kolom}")
    return errors


def pindai_tes(tests_dir: Path) -> tuple[set[str], set[str], set[str], list[tuple[str, set[str]]]]:
    """Kembalikan (TC, FR, UC yang dirujuk) dan daftar (TC, FR yang dicakup) per tes ber-ID."""
    tcs: set[str] = set()
    frs: set[str] = set()
    ucs: set[str] = set()
    pasangan: list[tuple[str, set[str]]] = []
    if not tests_dir.exists():
        return tcs, frs, ucs, pasangan
    for p in sorted(tests_dir.rglob("*.py")):
        teks = p.read_text(encoding="utf-8")
        pola = r"^[ \t]*def (test_tc_(\d+)_\w+)\(.*?\):(.*?)(?=\n\s*def |\nclass |\Z)"
        for m in re.finditer(pola, teks, re.S | re.M):
            tc = f"TC-{int(m.group(2)):03d}"
            tcs.add(tc)
            cakupan = re.search(r"Covers:\s*([^\n\"']+)", m.group(3))
            fr_tes: set[str] = set()
            if cakupan:
                for tok in re.findall(r"(FR-\d{2}|UC-\d{2})", cakupan.group(1)):
                    (frs if tok.startswith("FR") else ucs).add(tok)
                    if tok.startswith("FR"):
                        fr_tes.add(tok)
            pasangan.append((tc, fr_tes))
    return tcs, frs, ucs, pasangan


def periksa_tes(rows: list[dict], tests_dir: Path) -> list[str]:
    errors: list[str] = []
    ada_fr = {r["FR"] for r in rows}
    ada_uc = {u for r in rows for u in pisah(r["UC"])}
    ada_tc = {t for r in rows for t in pisah(r["TC"])}
    tc_per_fr = {r["FR"]: set(pisah(r["TC"])) for r in rows}
    tcs, frs, ucs, pasangan = pindai_tes(tests_dir)
    for tc in sorted(tcs - ada_tc):
        errors.append(f"tes merujuk {tc} yang tidak terdaftar di traceability.csv")
    for fr in sorted(frs - ada_fr):
        errors.append(f"tes merujuk {fr} yang tidak terdaftar di traceability.csv")
    for uc in sorted(ucs - ada_uc):
        errors.append(f"tes merujuk {uc} yang tidak terdaftar di traceability.csv")
    for tc, fr_tes in pasangan:
        if fr_tes and tc in ada_tc and not any(tc in tc_per_fr.get(fr, set()) for fr in fr_tes):
            errors.append(f"{tc} tidak termasuk TC milik FR yang dicakup tes ({', '.join(sorted(fr_tes))})")
    return errors


def periksa_model(root: Path) -> list[str]:
    errors: list[str] = []
    for p in sorted(root.glob("*/models.py")):
        for tabel in re.findall(r"db_table\s*=\s*[\"']([^\"']+)[\"']", p.read_text(encoding="utf-8")):
            if tabel not in TABEL_TERKUNCI:
                errors.append(f"{p.relative_to(root)}: db_table '{tabel}' di luar 24 tabel terkunci")
    return errors


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Pemeriksa traceability FR-UC-US-tabel-route-TC")
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent), help="akar repo")
    ap.add_argument("--csv", default=None, help="jalur traceability.csv (bawaan docs/traceability.csv)")
    args = ap.parse_args(argv)
    root = Path(args.root)
    path = Path(args.csv) if args.csv else root / "docs" / "traceability.csv"
    if not path.exists():
        print(f"GAGAL: {path} tidak ditemukan")
        return 1
    rows, errors = baca_csv(path)
    if not errors:
        errors += periksa_csv(rows)
        errors += periksa_tes(rows, root / "tests")
        errors += periksa_model(root)
    if errors:
        print("trace_check GAGAL:")
        for e in errors:
            print(f"  - {e}")
        return 1
    must = sum(1 for r in rows if r["prioritas"] == "Must")
    print(f"trace_check lulus: {len(rows)} FR ({must} Must), semua rujukan terdaftar.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
