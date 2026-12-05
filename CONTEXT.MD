# Konteks handoff — 5 Desember 2026

Tujuan, metode, hasil, dan riwayat keputusan Round 1–5 dijelaskan dalam [context_full.md](context_full.md).

Source utama tetap `solver.py` (QSNS hasil Round 4); fallback tetap `fallback_solver.py`. Round 5 belum menghasilkan keputusan pengganti.

## Status Round 5

- Screen awal, koreksi SQA, screen ulang, dan probe selesai. SQA diperbaiki dengan pembaruan replika even/odd; tiga tes tambahan lulus. Source valid: `round5/solvers/sqa_fixed.py`.
- Kandidat seleksi: TESB, SimCIM, dan dSB. SQA valid menempati peringkat keempat pada screen; source dan hasilnya tetap disimpan.
- Seleksi tersimpan: **140/150 run fisik**, termasuk enam diagnostik port SQA lama. Target ilmiahnya 144 run valid ditambah enam diagnostik. Sepuluh pasangan dSB belum selesai.
- Belum ada `standalone-decision.json`. Hybrid, assessment akhir, dan public Round 5 belum dijalankan. Jangan menjalankan generator laporan/paket final yang mengasumsikan tahap tersebut selesai.
- Sesi proses lama tidak lagi tersedia. Batas dispatch dalam `round5/experiments/session.json` telah lewat; kelanjutan eksperimen memerlukan alokasi waktu baru sebelum runner dapat melanjutkan.

## Bukti dan jalur yang berlaku

- Penjelasan: `round5/SOURCES.md`, `MAPPING.md`, `METHODS.md`, dan `screen/README.md`.
- Rencana seleksi yang berlaku: `round5/experiments/selection-corrected-plan.json`.
- Raw hasil/attempt: `round5/results/selection.jsonl` dan `selection-attempts.jsonl`.
- Runner yang berlaku: `round5/experiments/stage_b_corrected.py` dengan `runner_v3.py`.
- `selection-plan.json` adalah rencana awal yang tetap disimpan. `selection-execution-plan.json` dan `stage_b_amended.py` merupakan proposal lama yang tidak dieksekusi; jangan dipakai untuk melanjutkan.
- Source, fixture, dan helper yang tercantum dalam `round5/freezes/` harus tetap utuh. Koreksi tambahan memakai versi baru, bukan menimpa file beku.

Port SQA awal (`solvers/sqa.py`) salah memperbarui replika bertetangga serentak. Hasilnya hanya diagnostik implementasi, bukan bukti efektivitas SQA. Audit stasioneritas, source perbaikan, dan tes tersimpan. Parameter tidak dituning dari hasil perbaikan. Data screen ulang merupakan development yang sudah dikonsumsi.

## Preservasi dan GitHub

Seluruh **358 aset Round 4** tetap utuh menurut `round5/control/round4-assets.json`; pemeriksaan terakhir tidak menemukan perubahan. Jurnal pengguna tetap disimpan.

`.gitignore` mengizinkan `round4/`, `round5/`, `SOKA_*.md` (termasuk prompt Round 5), `CONTEXT.MD`, source, kit, jurnal, evidence, dan tools. Environment lokal, cache, serta unduhan belum selesai tetap diabaikan.

Tiga folder snapshot memiliki `.gitignore` historis sendiri. Saat menambahkan seluruh handoff ke Git, gunakan tambahan berikut agar metadata snapshot tidak terlewat:

```bash
git add -f round5/control round4/evidence/prior-handoff round4/confirmation/evidence/prior-core
```

Belum ada staging atau push yang dilakukan pada perubahan ini.

## Urutan kelanjutan penelitian

Selesaikan sepuluh pasangan seleksi yang tersisa dengan source, input, seed, dan limit tetap setelah waktu baru dialokasikan. Pilih satu kandidat dari panel lengkap; diagnosis dan tetapkan paling banyak dua desain hybrid sebelum data hybrid dibuka. Bandingkan parent lengkap dan pengganti komponen klasik dengan satu total budget. Bekukan pilihan sebelum assessment/public baru, lalu verifikasi ekspor lewat CLI asli dan checker CloudSim terbatas. Jangan memakai hasil public untuk memilih ulang source.
