# Round 4 — rancangan implementasi

Kontrol A adalah byte QSNS saat handoff Round 3. F mengubah engine: dispatch khusus satu/dua core, cache canonical digest dan owner task; komposisi objective tetap dalam urutan semula. Tes prarun memeriksa kesamaan stats, fitness nominal dan urutan evaluasi berbayar terhadap A pada n300/n1000 dengan guard waktu tidak mengikat.

Screenshot Test P-G-N dari pengguna menunjukkan 6.440/12.000 FE dalam 42,8 detik dan fitness tampilan 1,2255. Ini menjadi alasan memprioritaskan throughput engine. Angka tersebut disimpan bersama tiga gambar pada `evidence/user-test.json`; perbandingan berpasangan memakai run baru karena gambar tidak memuat seed numerik dan hash source.

B mengganti empat dari 16 proposal dengan pembalikan segmen antrean atau pemindahan blok dua/tiga task dalam VM yang sama. Ini adaptasi neighborhood 2-opt/Or-opt untuk antrean; tidak memakai rumus delta jarak TSP.

C mengganti empat proposal sesudah 24 batch stagnan dengan dua/tiga relokasi berantai. Task yang masuk ke VM menyebabkan task lain dari antrean itu dipindah pada langkah berikutnya. Kandidat antara dapat memburuk secara nominal, tetapi semua task tetap lengkap dan RAM-valid. Hanya hasil rantai lengkap yang dibayar; archive tetap strict actual improvement. Landasan mekanisme: Fred Glover, *Ejection chains, reference structures and alternating path methods for traveling salesman problems*, Discrete Applied Mathematics 65 (1996), 223–253, [full text penulis](https://leeds-faculty.colorado.edu/glover/fred%20pubs/266%20-%20TSP%20-%20Ejection%20Chains%20DAM%201996.pdf). Struktur reference TSP dan teorema sumber tidak direproduksi.

D mempertahankan proposal F, tetapi memakai tiga skenario dari estimasi publik: nominal dan dua pengali yang memvariasikan skala/kemiringan menurut panjang. Pengali dipatok sebelum outcome, dijepit [0,35; 2,5]. Ranking adalah setengah rata-rata ditambah setengah maksimum fitness relatif terhadap incumbent per skenario. Skenario adalah stress model, bukan distribusi actual yang dipelajari. E menggabungkan C dan D; F/C/D/E membentuk desain 2×2.

G menargetkan 12 task teratas menurut tardiness nominal dan kontribusi durasi pada VM kritis; tujuan dipilih menurut completion dari dua VM eligible acak. X memakai pertukaran dua task lawan satu atau rotasi satu task pada tiga VM. Empat slot proposal diganti; initializer, pool 16, top 3 + acak 1, FE/CPU/wall dan archive tetap. G/X adalah kontrol terpisah, tidak dicampurkan otomatis ke B–E.

Jika task kritis hanya mempunyai satu VM eligible, G memakai fallback pengurutan antrean. Kontras G/F mengukur kebijakan proposal ini secara keseluruhan, termasuk fallback; bukan efek pemilihan task saja.

RNG proposal tambahan terpisah dari RNG dasar. Robust screening menambah nominal CPU, bukan FE. Candidate duplikat canonical disaring sebelum pembayaran. Metadata dari generator/oracle dan komponen actual hanya untuk evaluator/offline; solver memakai estimasi dan scalar rounded yang diberikan SDK.

Protokol, sumber dan data dibekukan sebelum quality run. Training memilih hanya kelayakan G/X untuk maju; seleksi baru memilih berkas. Assessment/public/kausal tidak memilih ulang. Perbandingan memakai pasangan workload/seed dan bootstrap workload 10.000; interaksi dihitung logE+logF−logC−logD. Interval eksploratif.

Prioritas 7 diaktifkan setelah seluruh kandidat gagal gerbang seleksi core. L menambahkan Late Acceptance dengan history 50 batch pada engine F, memakai proposal dan screening nominal yang sama. Kandidat terbaik dari batch berbayar diterima sebagai current bila fitness-nya ≤ current atau < history slot; slot lalu diisi fitness current. Langkah memburuk/seri dapat diterima, sementara archive tetap schedule pertama yang mencapai strict rounded best. Pemakaian best-of-batch, history 50 dan resource guard adalah adaptasi proyek dari Burke–Bykov (2017), *The late acceptance Hill-Climbing heuristic*, EJOR 258(1),70–78, [DOI](https://doi.org/10.1016/j.ejor.2016.07.012).

Uji L memakai 12 basis sintetik baru dari master seed 2026120414, satu seed algoritma, serta A/F/L (36 run). Ukuran×keluarga error kembali seimbang; tidak ada tuning parameter. Rencana, kode, data dan perkiraan biaya dibekukan terpisah sebelum run L; diagnostik ini tidak mengganti keputusan utama atau memakai hasil assessment/public untuk memilih ulang. Estimasi saat deklarasi: seluruh run berakhir pada menit 264,51, ditambah reserve audit/handoff 30 menit.

Data baru: 12 training, 12 seleksi, 12 assessment; tiap ukuran 300/600/1000 mempunyai satu kasus tiap error family. Dua tier per ukuran, VM 12/32/64, RAM/cap/deadline/MIPS bervariasi; assessment menyisihkan Weibull dan dua blok SDSC di luar indeks custom terdahulu yang dapat direkonstruksi. Enam fixture kausal berbagi dua basis assessment dengan jobs/VM/deadline/cap/bounds tetap. Publik adalah dashboard yang telah dikonsumsi.

Rujukan tambahan: Croes (1958), *A Method for Solving Traveling-Salesman Problems*, [DOI 10.1287/opre.6.6.791](https://doi.org/10.1287/opre.6.6.791); Jin–Olhofer–Sendhoff (2002), model management, DOI 10.1109/TEVC.2002.800884; Beiranvand–Hare–Lucet (2017), benchmarking, DOI 10.1007/s11081-017-9366-1. Langkah, parameter, scenario set dan resource guard di sini adalah adaptasi proyek.
