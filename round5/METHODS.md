# Round 5 — metode eksperimen

## Pertanyaan dan kontrol

Studi menguji apakah kernel quantum-inspired pada CPU memberi manfaat penjadwalan di bawah batas SOKA, kemudian apakah satu integrasi terukur layak mengganti kontrol. Baseline A adalah source QSNS akhir Round 4 yang diperiksa ulang, bukan metode yang diasumsikan dari putaran lama. Engine F merupakan kontrol biaya implementasi. Semua perbandingan utama memakai pengukuran berpasangan dalam sesi Round 5.

QSNS memulai dari EDD-MCT, mencoba konstruktor objective-aware dengan urutan EDD/LPT/SPT, lalu membuat pool 16 perubahan antrean. Tiga kandidat nominal terbaik dan satu acak dibayar. Archive menyimpan schedule pertama yang mencapai rounded fitness terbaik. Kalibrasi durasi dinonaktifkan. Source A dan F dipertahankan persis di `control/`.

## Kandidat dan pemetaan

Empat kandidat independen adalah dSB, TESB, SimCIM, dan SQA. Sumber, persamaan, parameter tetap, serta perubahan dari paper dijelaskan di `SOURCES.md`; CQGA dan FOG-QIEA ditunda setelah metode lengkap dibaca karena detail reproduksi masih ambigu.

Wrapper independen hanya memakai EDD-MCT dan blok lokal. Wrapper tidak menerima konstruktor atau mesin proposal QSNS. Maksimal sepuluh bit mengubah VM eligible dan insertion key sepuluh task berbeda. Task lain mempertahankan assignment serta urutan relatif. Koefisien kuadratik diturunkan dari fitness nominal lengkap pada Hamming weight 0/1/2. Interaksi orde lebih tinggi diabaikan, sehingga ini aproksimasi lokal. State yang direkam setiap delapan iterasi, ditambah state awal/akhir, diranking menurut energi asli, bukan dirata-ratakan sebagai residual energy paper. Kandidat kemudian didecode, didedup berdasarkan schedule, lalu dinilai ulang secara nominal sebelum memakai FE aktual.

`MAPPING.md` menurunkan field, coupling, offset, ukuran, dan biaya. Seluruh kombinasi bit valid terhadap kelengkapan task dan RAM. Tidak ada repair atau auxiliary. B=10 memiliki 56 jangkar, 45 coupling, sepuluh field, serta matriks float64 800 byte; total RSS mencakup jauh lebih banyak daripada matriks tersebut. SA, Metropolis dengan tenure tiga, dan sampling acak memakai energi serta decoder yang sama. Enumeration blok B=8 menjadi kontrol langsung pada gerbang kecil.

## Tahap dan independensi data

| Tahap | Alokasi sebelum outcome | Fungsi |
|---|---|---|
| Pemetaan | Enam blok B=8; seluruh 256 state | Memeriksa energi dan hubungannya dengan nominal fitness |
| Screen awal | Enam workload 50–150 task × dua seed × sembilan metode | Kelayakan awal pada FE 256, CPU 1,5 detik, wall 6 detik |
| Rescue SQA | Enam workload development yang sama × dua seed × A/random/SQA diperbaiki | Memvalidasi koreksi, memakai limit identik |
| Probe | 300 task ketat dan 1.000/64 normal | Kontrak/resource pada limit asli; bukan pemilihan dari satu kasus |
| Seleksi standalone | 12 workload baru × dua seed × A/F/random/TESB/SimCIM/dSB | Memilih satu kandidat baru dan kontrol klasik |
| Hybrid | Data khusus yang belum dipakai; alokasi dari biaya seleksi | Diagnosis, parent, dan penggantian komponen klasik |
| Assessment | 12 workload baru × dua seed; source terpilih sudah beku | Penilaian akhir tanpa tuning |
| Kausal | Dua basis aktual tetap × tiga varian estimasi | Respons terhadap estimasi saja; dua basis independen |
| Public | Enam instance × tiga seed | Dashboard BKS dan Q/S/E/K dengan anchor resmi |

Master seed adalah 2026120505, dengan stream SeedSequence terpisah per role dan faktor. Panel utama menyeimbangkan ukuran 300/600/1.000 serta empat keluarga error estimasi, kedua tier, eligibility RAM, komposisi VM, jitter MIPS, deadline, dan cap. Assessment memasukkan Weibull dan dua blok SDSC yang berbeda dari indeks custom lama yang dapat direkonstruksi. Tidak ada fixture hash identik dengan fixture custom terdahulu. Pool sumber SDSC telah digunakan sebelumnya; overlap dengan data public yang tidak dapat direkonstruksi tetap tidak diketahui.

Generator, distribusi faktor, dan source pool yang sama membatasi independensi substantif. Label keluarga bukan replikasi hidden set. Beberapa faktor berkorelasi dalam panel 12 workload; tabel per faktor bersifat deskriptif. Workload public dan data semua putaran lama merupakan development/reference. Data yang dipakai memperbaiki implementasi tidak disebut holdout murni.

## Koreksi SQA dan retensi hasil

Port SQA awal memperbarui replika bertetangga secara simultan. Distribusi target tidak stasioner menurut audit matriks transisi. Ini kesalahan implementasi studi, bukan hasil negatif terhadap metode SQA. Perbaikannya memakai pembaruan even/odd; jumlah replika ganjil diperbarui sekuensial. Tiga tes baru mencakup stasioneritas dengan field, kesesuaian actual sweep terhadap conditional update skalar, dan kontrak SDK.

Source, freeze, rencana, dan raw rows lama tidak diubah. Stage B berhenti pada batas antarjob tanpa mematikan optimizer child. Dari 34 run yang sudah selesai, 28 hasil valid dipertahankan sebagai perbandingan dan enam port SQA lama dipertahankan sebagai diagnostik. Delapan belas job port lama yang belum dimulai dibatalkan. Setelah screen terkoreksi, dSB menjadi kandidat ketiga dan mendapat 24 job pada fixture/seed seleksi yang sama. Rencana koreksi memiliki `planned_epoch` per identitas agar job lama dan tambahan sama-sama dapat diaudit secara prospektif. Proposal exclusion sebelum permintaan perbaikan tetap disimpan sebagai proposal yang tidak dieksekusi.

SQA yang diperbaiki valid dan seluruh enam workload membaik dari inisialisasi, tetapi peringkat screen-nya keempat. Probe besar yang menjanjikan tidak dipakai untuk mengubah gerbang. Hasil port lama hanya masuk total biaya fisik, bukan peringkat atau klaim efektivitas SQA.

## Perbandingan dan keputusan

Untuk setiap pasangan metode/kontrol, hitung log rasio fitness pada path dan seed yang sama. Rata-ratakan antar-seed dalam satu workload, lalu antar-workload. Pengurangan geometrik adalah `100 × (1 − exp(mean log ratio))`; angka positif berarti metode menurunkan fitness. Bootstrap 10.000 kali mengambil ulang workload, bukan menganggap seed sebagai workload baru. Interval 95% bersifat deskriptif tanpa koreksi multipel.

Screen mensyaratkan nol kegagalan, nol invalid/unpaid/archive error, perbaikan dari inisialisasi pada minimal empat dari enam workload, dan rasio geometrik terhadap A maksimal 1,5. Tiga peringkat terbaik maju; dalam selisih 0,5%, CPU lebih rendah dipilih. Standalone memilih berdasarkan fitness akhir; kedekatan 0,5% dipecahkan dengan checkpoint FE 10/25/50%, kemudian CPU. Kontrol yang lebih sederhana diprioritaskan dalam kedekatan 1%.

Hybrid hanya layak dipromosikan jika pengurangan fitness minimal 1%, batas bawah interval di atas nol, mayoritas workload menang, dan nol kegagalan terhadap kontrol terkuat serta parent lengkapnya. Komponen quantum-inspired juga dibandingkan dengan pengganti klasik yang berbagi pemetaan dan total resource. Konfigurasi, alokasi, dan keputusan setiap tahap disimpan sebelum data tahap berikutnya dijalankan. Hasil public tidak mengubah pemilihan source.

## Resource dan verifikasi

Limit asli berasal dari kit: FE 5n/20n untuk ketat/normal; CPU 15/25/40 detik menurut n≤300/≤700/>700; wall dua kali CPU; RAM 512/512/1.024 MB; batch maksimal 256. Kandidat memakai guard CPU/wall 85%: maksimum CPU proses dan wall yang diskalakan ke batas CPU. Waktu menunggu evaluator juga dapat membuat guard wall lebih dahulu tercapai. Semua warm-up, fitting, kernel, decode, deduplikasi, konstruksi, dan komunikasi masuk waktu proses. Evaluator aktual hanya menyediakan rounded scalar serta feasibility kepada controller.

Optimizer berjalan serial dengan thread native satu. Mains dan sysfs mode performance diperiksa tiga kali sebelum dispatch, kemudian setiap 0,5 detik. Hasil pertama yang valid lingkungan disimpan tanpa memilih berdasarkan fitness. Attempt yang tidak valid lingkungan dipertahankan. Batas sesi tetap lima jam dengan penghentian dispatch pada menit 255 dan cadangan pengiriman 30 menit.

Audit akhir memeriksa source/data/freeze, limit, resource, first paid archive, deduplikasi, paritas Oracle saved/fast/detail, dan preservasi seluruh aset Round 4. Berkas ekspor sendiri diperiksa melalui CLI judge asli pada kasus ketat dan terbesar. CloudSim Plus 8.5.7 yang sudah dipin dipakai pada sampel yang ditentukan sebelum outcome; timing independen dibandingkan pada toleransi 10⁻⁴ detik. Objective tetap komposisi Python resmi. Checker memakai skala MI/MIPS bersama ×10⁶ serta epsilon event 10⁻⁷ detik; batas presisi tersebut tetap berlaku.
