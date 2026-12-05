# Round 5 — screen independen

**TESB, SimCIM, dan dSB maju ke seleksi lanjutan.** SQA yang diperbaiki valid, tetapi berada di urutan keempat. Sampling acak menjadi kontrol klasik dengan pemetaan yang sama.

| Metode | Rasio fitness terhadap QSNS | Workload membaik dari jadwal awal | Status |
|---|---:|---:|---|
| TESB | 1,0420 | 6/6 | Maju |
| SimCIM | 1,0507 | 6/6 | Maju |
| dSB | 1,0896 | 6/6 | Maju |
| SQA, pembaruan replika diperbaiki | 1,1530 | 6/6 | Valid; peringkat keempat |

Rasio lebih kecil lebih baik. Seluruh metode memenuhi gerbang kelayakan; hanya tiga peringkat terbaik yang maju. Hasil screen menunjukkan defisit terhadap QSNS, belum menentukan hasil pada ukuran besar.

Screen awal mencakup enam workload × dua seed × sembilan metode, dengan FE 256, CPU 1,5 detik, dan wall 6 detik. Setelah audit kernel, SQA diuji ulang bersama QSNS dan sampling acak pada enam workload development yang sama, memakai seed dan limit yang sama (36 run). Peringkat SQA memakai kontrol QSNS dalam kohort pengulangan itu. Tidak ada parameter yang dituning dari hasil tersebut.

## Koreksi SQA

Port pertama memperbarui replika Trotter yang bertetangga secara serentak. Uji matriks transisi menunjukkan distribusi Boltzmann tidak stasioner: residual maksimum 0,032681. Port diperbaiki dengan sub-sweep even/odd; jumlah replika ganjil memakai pembaruan sekuensial. Tes stasioner, kesesuaian dengan conditional update skalar, serta kontrak SDK lulus. Residual referensi checkerboard sebesar 1,11×10⁻¹⁶.

Source dan seluruh hasil port lama tetap disimpan sebagai diagnostik implementasi, terpisah dari bukti performa SQA yang valid. Tujuh tes awal belum mencakup stasioneritas; tiga tes tambahan menutup kekurangan itu.

SQA yang diperbaiki juga menyelesaikan probe original-limit pada 300 task ketat dan 1.000 task / 64 VM normal. Pada probe besar, fitness SQA 0,585731 dan QSNS 0,596949. Satu probe tersebut tidak mengganti aturan pemilihan berdasarkan keseluruhan screen.

## Biaya screen

| Metode / kohort | Mean FE terpakai | CPU solver (detik) | Wall (detik) | Peak RSS (KiB) |
|---|---:|---:|---:|---:|
| QSNS / awal | 100,0% | 0,126 | 0,372 | 22.624 |
| Engine F / awal | 100,0% | 0,120 | 0,360 | 22.676 |
| dSB / awal | 100,0% | 0,351 | 0,602 | 38.932 |
| Sampling acak / awal | 100,0% | 0,310 | 0,573 | 38.328 |
| SA / awal | 100,0% | 0,998 | 1,261 | 38.780 |
| SimCIM / awal | 100,0% | 0,369 | 0,626 | 38.744 |
| Metropolis + tenure / awal | 99,2% | 1,183 | 1,447 | 38.724 |
| TESB / awal | 100,0% | 0,482 | 0,746 | 38.740 |
| SQA diperbaiki / ulang | 54.2% | 1.296 | 1.438 | 37,908 |

Seluruh run yang ditampilkan memenuhi kontrak schedule dan resource. Biaya fitting, kernel, decode, nominal calls, deduplikasi dan hasil setiap seed tersedia dalam raw rows; biaya tersebut seluruhnya masuk waktu solver.

[Sumber dan adaptasi](../SOURCES.md), [pemetaan](../MAPPING.md), [keputusan terkoreksi](../experiments/screen-corrected-decision.json), [hasil awal](../reports/screen-summary.json), [hasil SQA diperbaiki](../reports/screen-sqa-fixed-summary.json), dan [probe perbaikan](../reports/probes-sqa-fixed-summary.json).

CQGA dan FOG-QIEA ditunda karena detail reproduksi masih ambigu setelah metode lengkap dibaca. Keduanya tidak diberi nilai performa. Keempat kandidat Ising berbagi decoder, energi, serta aturan pemilihan jadwal; kontrol SA, Metropolis dengan tenure, dan sampling acak memakai pemetaan yang sama.
