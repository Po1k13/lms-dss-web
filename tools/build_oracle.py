#!/usr/bin/env python3
"""Membuat `docs/oracle-saw.xlsx`: oracle perhitungan SPK (Keputusan-Proyek.md §4, §7).

Seluruh kolom hitung berupa RUMUS Excel (bukan nilai hasil Python), sehingga hasilnya dapat dibuka dan
diperiksa di Excel/LibreOffice. Data siswa semuanya sintetis (contoh ilustrasi). Dua lembar:

- `Olimpiade`: konfigurasi contoh SRS Tabel 8.5 (bobot 35/30/20/15; syarat jenjang, nilai Matematika >= 80,
  rubrik Matematika & logika >= 3; kuota 2). Berisi siswa A dan B dari SRS Tabel 8.6-8.9.
- `Robotika`: syarat hanya jenjang; dua mapel terkait; menunjukkan DATA_TIDAK_CUKUP dan kelengkapan tepat
  70% (pada Olimpiade, kelengkapan < 70% tidak dapat terjadi karena syarat nilai dan rubrik mewajibkan
  C1 dan C2 berdata).

Jalankan: `python tools/build_oracle.py` (tes `tests/test_oracle.py` mengevaluasi rumusnya).
"""

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

KELUARAN = Path(__file__).resolve().parent.parent / "docs" / "oracle-saw.xlsx"
HDR, FIRST = 14, 15

KOLOM_INPUT = [
    "Nama (fiktif)",
    "Kelas",
    "Jenjang",
    "Nilai mapel 1",
    "Nilai mapel 2",
    "Rubrik kompetensi 1",
    "Rubrik kompetensi 2",
    "Minat (Likert)",
    "Prestasi terverifikasi tertinggi (0 = tidak ada)",
    "Prestasi menunggu (jumlah, tidak dihitung)",
    "Urut nama (penentu seri terakhir)",
]
KOLOM_HITUNG = [
    "Syarat jenjang",
    "Syarat nilai",
    "Syarat kompetensi",
    "Status filter",
    "x1 (C1)",
    "x2 (C2)",
    "x3 (C3)",
    "x4 (C4)",
    "r1",
    "r2",
    "r3",
    "r4",
    "w.r C1",
    "w.r C2",
    "w.r C3",
    "w.r C4",
    "Sigma w data",
    "Kelengkapan (%)",
    "Status akhir",
    "Skor",
    "Kunci urut",
    "Peringkat",
    "Dalam kuota",
    "Jumlah saran (r < ambang)",
]

SHEETS = {
    "Olimpiade": {
        "judul": "Olimpiade Matematika Tingkat Kota (contoh ilustrasi, sintetis) - SRS Tabel 8.5",
        "bobot": (35, 30, 20, 15),
        "kuota": 2,
        "min_nilai": 80,
        "min_rubrik": 3,
        "n_mapel": 1,
        # nama, kelas, jenjang, nilai1, nilai2, rubrik1, rubrik2, minat, prestasi, menunggu, urut
        "siswa": [
            ("Ayu", "X-A", "X", 87, None, 4, 3, 4, 3, 0, 1),  # SRS siswa A: 81,7
            ("Budi", "XI-A", "XI", 84, None, 3, 3, None, 0, 0, 2),  # SRS siswa B: 64,9 (C3 kosong, C4 = 0)
            ("Cahya", "X-B", "X", 72, None, 2, 3, 5, 2, 0, 3),  # gagal nilai dan kompetensi
            ("Dimas", "X-A", "X", 80, None, 3, 3, 3, 2, 0, 4),  # tepat di batas syarat
            ("Eka", "X-A", "X", None, None, 3, 3, 4, 1, 0, 5),  # nilai kosong: perlu dilengkapi
            ("Fajar", "XI-A", "XII", 90, None, 4, 4, 5, 4, 0, 6),  # gagal jenjang
            ("Gita", "X-B", "X", 90, None, 3, 3, 3, 1, 0, 7),  # seri skor 69,0 dengan Hana dan Indra
            ("Hana", "X-B", "X", 80, None, 4, 4, 2, 1, 0, 8),  # seri skor; C1 lebih rendah
            ("Indra", "X-A", "X", 90, None, 3, 3, 3, 1, 0, 9),  # seri penuh dengan Gita: urut nama
            ("Joko", "XI-A", "XI", 82, None, 3, None, None, 0, 1, 10),  # redistribusi; prestasi menunggu
        ],
    },
    "Robotika": {
        "judul": "Kompetisi Robotika (contoh ilustrasi, sintetis): syarat hanya jenjang, dua mapel terkait",
        "bobot": (30, 30, 25, 15),
        "kuota": 3,
        "min_nilai": None,
        "min_rubrik": None,
        "n_mapel": 2,
        "siswa": [
            ("Kirana", "X-A", "X", 80, 90, 4, 4, 4, 2, 0, 1),  # lengkap: 81,5
            ("Lintang", "X-B", "X", 70, None, None, None, None, 0, 0, 2),  # hanya C4: 15% -> tidak cukup
            ("Mawar", "X-A", "X", 75, 80, 3, None, None, 1, 0, 3),  # kelengkapan 75%: 65,0
            ("Nadia", "XI-A", "XI", 60, 70, None, None, 3, 0, 2, 4),  # kelengkapan tepat 70%: 49,3
        ],
    },
}


def _formula_baris(cfg, n, last):
    b1, b2, b3, b4 = (f"$B${r}" for r in range(2, 6))
    nilai = (
        f'IF(OR(D{n}="",E{n}=""),"",AVERAGE(D{n}:E{n}))' if cfg["n_mapel"] == 2 else f'IF(D{n}="","",D{n})'
    )
    f = {}
    f["L"] = f'=IF(OR(C{n}=$D$2,C{n}=$D$3),"OK","GAGAL")'
    f["M"] = (
        f'=IF(D{n}="","KOSONG",IF(D{n}>=$B$10,"OK","GAGAL"))' if cfg["min_nilai"] is not None else '="N/A"'
    )
    f["N"] = (
        f'=IF(F{n}="","KOSONG",IF(F{n}>=$B$11,"OK","GAGAL"))' if cfg["min_rubrik"] is not None else '="N/A"'
    )
    f["O"] = (
        f'=IF(COUNTIF(L{n}:N{n},"GAGAL")>0,"TIDAK_MEMENUHI",'
        f'IF(COUNTIF(L{n}:N{n},"KOSONG")>0,"PERLU_DILENGKAPI","MEMENUHI"))'
    )
    f["P"] = f"={nilai}"
    f["Q"] = f'=IF(COUNT(F{n}:G{n})=0,"",AVERAGE(F{n}:G{n}))'
    f["R"] = f'=IF(H{n}="","",H{n})'
    f["S"] = f"=I{n}"
    for kol_r, kol_x, skala in zip("TUVW", "PQRS", ("$C$2", "$C$3", "$C$4", "$C$5"), strict=True):
        f[kol_r] = f'=IF({kol_x}{n}="","",{kol_x}{n}/{skala})'
    for kol_k, kol_r, bobot in zip(("X", "Y", "Z", "AA"), "TUVW", (b1, b2, b3, b4), strict=True):
        f[kol_k] = f'=IF({kol_r}{n}="","",{kol_r}{n}*{bobot})'
    f["AB"] = (
        f'=IF(O{n}<>"MEMENUHI","",IF(T{n}="",0,{b1})+IF(U{n}="",0,{b2})+IF(V{n}="",0,{b3})+IF(W{n}="",0,{b4}))'
    )
    f["AC"] = f'=IF(AB{n}="","",AB{n}/SUM($B$2:$B$5)*100)'
    f["AD"] = f'=IF(O{n}<>"MEMENUHI",O{n},IF(AC{n}<$B$7,"DATA_TIDAK_CUKUP","MEMENUHI"))'
    f["AE"] = f'=IF(AD{n}<>"MEMENUHI","",ROUND(SUM(X{n}:AA{n})/AB{n}*100,1))'
    f["AF"] = (
        f'=IF(AE{n}="","",ROUND(AE{n}*10,0)*100000000000+ROUND(AC{n},0)*100000000'
        f'+(IF(P{n}="",-1,ROUND(P{n},2))*100+100)*1000+(1000-K{n}))'
    )
    f["AG"] = f'=IF(AF{n}="","",RANK(AF{n},$AF${FIRST}:$AF${last}))'
    f["AH"] = f'=IF(AG{n}="","",IF(AG{n}<=$B$9,"YA","TIDAK"))'
    f["AI"] = f'=IF(AE{n}="","",COUNTIF(T{n}:W{n},"<"&$B$8))'
    return f


def bangun() -> Workbook:
    wb = Workbook()
    wb.remove(wb.active)
    tebal = Font(bold=True)
    isi = PatternFill("solid", fgColor="E8F0FE")
    for nama, cfg in SHEETS.items():
        ws = wb.create_sheet(nama)
        ws["A1"] = cfg["judul"]
        ws["A1"].font = tebal
        for i, (label, w, s) in enumerate(
            zip(("Bobot C1", "Bobot C2", "Bobot C3", "Bobot C4"), cfg["bobot"], (100, 4, 5, 5), strict=True)
        ):
            ws.cell(row=2 + i, column=1, value=label)
            ws.cell(row=2 + i, column=2, value=w).fill = isi
            ws.cell(row=2 + i, column=3, value=s).fill = isi
        ws["C1"] = "Skala S"
        ws["D1"] = "Jenjang diizinkan"
        ws["D2"], ws["D3"] = "X", "XI"
        for baris, label, nilai in (
            (7, "Ambang kelengkapan (%)", 70),
            (8, "Ambang saran (r <)", 0.6),
            (9, "Kuota", cfg["kuota"]),
            (10, "Min nilai mapel 1 (syarat)", cfg["min_nilai"]),
            (11, "Min rubrik kompetensi 1 (syarat)", cfg["min_rubrik"]),
        ):
            ws.cell(row=baris, column=1, value=label)
            ws.cell(row=baris, column=2, value=nilai).fill = isi
        ws["A12"] = "Catatan: semua data sintetis (contoh ilustrasi). Kolom L-AI berisi rumus."
        for j, judul in enumerate(KOLOM_INPUT + KOLOM_HITUNG, start=1):
            c = ws.cell(row=HDR, column=j, value=judul)
            c.font = tebal
        last = FIRST + len(cfg["siswa"]) - 1
        for i, baris in enumerate(cfg["siswa"]):
            n = FIRST + i
            for j, v in enumerate(baris, start=1):
                c = ws.cell(row=n, column=j, value=v)
                c.fill = isi
            for kol, rumus in _formula_baris(cfg, n, last).items():
                ws[f"{kol}{n}"] = rumus
        ws.column_dimensions["A"].width = 30
        for j in range(2, len(KOLOM_INPUT + KOLOM_HITUNG) + 1):
            ws.column_dimensions[get_column_letter(j)].width = 14
        ws.freeze_panes = ws.cell(row=FIRST, column=2)
    return wb


if __name__ == "__main__":
    KELUARAN.parent.mkdir(parents=True, exist_ok=True)
    bangun().save(KELUARAN)
    print(f"Ditulis: {KELUARAN}")
