# Round 5 — pemetaan jadwal lokal dan konvensi energi

Setiap blok memilih B≤10 task berbeda dari incumbent berbayar. Bit x_i=0 mempertahankan assignment dan posisi task tersebut; x_i=1 memakai satu tujuan VM eligible dan insertion key yang ditentukan ketika blok dibuat. Sebagian operasi mengubah urutan dalam VM yang sama. Task di luar blok mempertahankan assignment dan urutan relatifnya. Seluruh kombinasi bit tetap lengkap dan RAM-valid; tidak ada kode assignment ilegal maupun repair.

Decoder menghapus semua task aktif dari antrean asal, menambahkannya ke antrean tujuan dengan insertion key tetap, lalu mengurutkan key dan ID. Task yang tidak berubah memakai key posisi semula. Ini neighborhood terbatas yang mencakup perpindahan dan pengurutan, bukan representasi seluruh jadwal yang mungkin.

## Energi yang dibangun

f(x) adalah fitness nominal SOKA lengkap pada hasil decode, menggunakan estimasi publik dan physics SDK yang diperiksa ulang. Koefisien dibentuk dari titik jangkar:

```text
c      = f(0)
l_i    = f(e_i) − c
q_ij   = f(e_i+e_j) − c − l_i − l_j, i<j
E_Q(x) = c + Σ l_i x_i + Σ_(i<j) q_ij x_i x_j
```

Energi tepat pada Hamming weight 0, 1, dan 2. Makespan, dispatch core, indikator terlambat, DI, dan soft caps dapat membentuk interaksi orde lebih tinggi; energi kuadratik mengabaikan residual itu. Penurunan energi tidak menjamin penurunan fitness nominal atau aktual. Jadwal hasil kernel diperiksa kembali dengan model nominal sebelum dipilih untuk FE berbayar.

B=10 memerlukan 56 titik jangkar (nilai incumbent digunakan kembali), 45 coupling tak berarah, 10 field, dan nol auxiliary. Matriks dense float64 berukuran 10×10 = 800 byte. Decoder, cache schedule dan model durasi memerlukan memori tambahan yang diukur melalui RSS proses; biaya total tidak dibatasi pada ukuran matriks. Konstruksi energi memerlukan O(B²) decode/nominal evaluation, dan dense kernel O(B²) per sweep; SQA juga memakai P=8 replika. Input besar tidak diubah menjadi QUBO n×m dense.

## QUBO ke Ising

Dengan Q simetris, diagonal nol, dan Q_ij=q_ij:

```text
E_Q(x) = c + lᵀx + ½xᵀQx
x      = (s+1)/2, s∈{−1,+1}^B
J      = −Q/4
h      = −l/2 − Q1/4
offset = c + Σl/2 + Σ_(i<j)q_ij/4
E_I(s) = −½sᵀJs − hᵀs + offset
```

Field dipertahankan pada seluruh kernel. Tes exhaustive memakai seluruh bitstring B=1..8 pada 40 QUBO acak, termasuk offset dan field. Physics nominal juga dibandingkan dengan SDK pada seluruh decode blok kecil. Ini menguji konvensi dan implementasi; tidak mengubah aproksimasi menjadi pemetaan exact full-fitness.

## Kontrol dan gerbang

Empat kernel memakai blok, koefisien, decoder dan aturan evaluasi yang sama: dSB, TESB, SimCIM dan SQA. Kontrol memakai SA, Metropolis dengan tabu tenure 3, serta sampling acak pada energi yang identik. Kontrol enumeration pada blok B=8 membandingkan minimum energi dan minimum fitness nominal secara terpisah; biaya fitting, kernel, serta decode dicatat.

Pemetaan ini tidak menyimpan daftar skor lengkap sebagai diagonal one-hot. Sepuluh bit merepresentasikan 1.024 kombinasi operasi; hanya 56 titik jangkar yang membentuk model, sedangkan kernel dapat menghasilkan kombinasi yang belum dinilai. Enumeration tetap disertakan pada blok kecil agar biaya kernel tidak disamarkan sebagai manfaat pencarian.

Gerbang ditetapkan sebelum hasil: median korelasi peringkat energi/fitness nominal ≥0,5 dan minimum energi tidak memperburuk nominal incumbent pada setidaknya empat dari enam blok baru. Hasil aktual: median korelasi 0,991082; lima dari enam blok memenuhi syarat non-worse. Data ini telah dikonsumsi sebagai development. Penilaian scheduling berikutnya memakai fixture baru dan evaluator aktual; hasil gate tidak dianggap bukti keunggulan scheduling.

## Wrapper independen

Wrapper mulai dari EDD-MCT, lalu berulang kali membangun blok pada archive berbayar. Sampai 16 state berenergi rendah didecode, didedup berdasarkan jadwal, dan diranking ulang dengan nominal fitness; tiga terbaik dan satu acak dibayar. Archive hanya berubah saat rounded actual fitness membaik. Wrapper tidak memakai konstruktor objective-aware ataupun proposal/refinement QSNS; perbedaan search scope tersebut dilaporkan pada perbandingan end-to-end.

Semua pembentukan blok, fitting, sampling, warm-up, decoding, cache dan komunikasi masuk CPU/wall proses. Hanya evaluator aktual yang menghabiskan FE. Replika dan skor energi bukan FE aktual.
