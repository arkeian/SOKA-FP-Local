# Round 5 — sumber dan adaptasi

Metode lengkap dan kode penulis yang tersedia diperiksa pada 4 Desember 2026. Tiga belas PDF pengguna di `Journals/` dipertahankan; salinan referensi Round 5 berada di `papers/`. URL unduhan, versi, status lisensi, ukuran, dan hash dicatat dalam `papers/source-map.json`. Metadata tanggal dibandingkan dengan registry DOI dalam `papers/registry-metadata.json`.

| Metode | Publikasi | Metode yang diperiksa dan keputusan |
|---|---|---|
| [dSB — Goto dkk.](https://doi.org/10.1126/sciadv.abe7953) | 2021; PDF 3 Februari, issue registry 5 Februari | PDF lengkap pengguna; dinamika dan Methods dibaca. Implementasi CPU diteruskan. |
| [TESB](https://www.nature.com/articles/s42005-026-02538-2) | 10 Februari 2026 | PDF lengkap, gambar metode, supplement resmi, serta kode CPU penulis diperiksa. Diteruskan. |
| [SimCIM — Tiunov dkk.](https://doi.org/10.1364/OE.27.010288) | 2019 | Manuskrip lengkap pengguna dibaca. Kode asli penulis tidak ditemukan pada penelusuran sumber dan paper; implementasi diturunkan dari persamaan. Diteruskan dengan adaptasi CPU yang dinyatakan. |
| [SQA — Santoro dkk.](https://doi.org/10.1126/science.1068774) | Jurnal 29 Maret 2002; manuskrip 14 Mei 2002 | Manuskrip lengkap, coupling Trotter, dan jadwal annealing dibaca. Port awal diperbaiki dan diuji ulang. |
| [FOG-QIEA — Hammouda dkk.](https://www.nature.com/articles/s41598-025-33627-x) | 1 Februari 2026, meskipun DOI memuat 2025 | PDF lengkap dan Algorithm 4 halaman 11 diperiksa, termasuk secara visual. Reproduksi bernama ditunda. |
| [CQGA — Hussain dkk.](https://doi.org/10.1016/j.jpdc.2024.104920) | Online 17 Mei 2024; issue September 2024 | Metode lengkap pada author upload, bagian 5.1–5.8 dan Table 2, dibaca melalui peramban. Unduhan PDF langsung mendapat 403; akses publisher terbatas. Reproduksi bernama ditunda. |
| [QIEA — Han dan Kim](https://doi.org/10.1109/TEVC.2002.804320) | 2002 | Tidak digunakan sebagai pengganti atau tambahan kandidat yang beririsan. |

## Mekanisme dan perubahan untuk SOKA

**dSB.** Persamaan 17–18 memakai integrasi symplectic Euler, gaya dari tanda posisi spin, dan dinding inelastik pada amplitudo ±1. Implementasi mempertahankan linear fields. Blok lokal berisi maksimal 10 bit; konfigurasi tetap 64 iterasi dan delapan sampel. Eksperimen perangkat keras skala besar dari paper tidak direproduksi.

**TESB.** Persamaan 9–10 menambahkan penalti dari riwayat konfigurasi. Port memakai α=0,9, β=1, minibatch dua, serta coupling fase checking 0,05. Warm-up dan checking memakai keadaan awal terpisah. Konfigurasi diperkecil menjadi 64 iterasi dan delapan sampel, dibanding 10.000 iterasi dan 100 sampel pada eksperimen paper. Ini adaptasi blok lokal, bukan klaim reproduksi benchmark Max-Cut paper. Ablation dSB memisahkan kontribusi mekanisme tabu.

**SimCIM.** Persamaan 5–6 menghasilkan evolusi amplitudo kontinu dengan clipping, momentum β=0,9, dan gaya coupling/field. Port NumPy CPU memakai pump tanh, noise 0,01, serta coupling 0,2 yang ditetapkan sebelum quality screen. Jadwal lokal dan konvensi pembaruan momentum disebutkan secara eksplisit pada source. Port tidak memakai TensorFlow, PyTorch, atau GPU.

**SQA.** Path-integral Monte Carlo memakai PT=1, delapan replika periodik, Γ linear 2,5 menuju 10⁻⁶, delapan sweep warm-start classical annealing, dan 64 sweep annealing. Graph lokal dense dan linear fields menggantikan lattice spin pada paper. Warm-start lokal memakai helper SA yang sama dengan kontrol (suhu 1,5 menuju 0,01 dan memilih state terbaik yang dikunjungi); paper memakai pendinginan awal 3 menuju PT. Ini perubahan implementasi lokal yang tetap, bukan reproduksi persis protokol warm-start paper. Perbaikan hanya mengubah urutan pembaruan replika: even/odd untuk jumlah genap, sekuensial untuk jumlah ganjil. Seluruh parameter, decoder, FE, dan guard tetap. Tes distribusi stasioner dan actual sweep memvalidasi perubahan itu. SQA tidak memakai lompatan acak yang diberi nama “tunneling”.

**FOG-QIEA.** Nilai `corr(t,j)`, inisialisasi/pembaruan θ, dan normalisasi representasi biner/kategorikal belum cukup tegas untuk reproduksi bernama dalam batas waktu rescue. Kode penulis tidak disediakan. Penundaan ini merupakan keputusan reproduksi, bukan hasil kegagalan performa keluarga QIEA.

**CQGA.** Kondisi pengukuran bit pada teks berlawanan dengan Algorithm 2; hubungan 120 qubit, tiga gene, serta 40 bit per gene dengan decoder task-ke-banyak-VM belum jelas. Setelah metode dibaca, port bernama ditunda agar detail tersebut tidak diciptakan sendiri. Model workflow, dependency, dan objective paper juga berbeda dari SOKA.

## Kode penulis dan lisensi

Kode [TESB](https://github.com/Tao-qubit/Tabu-Enhanced-Simulated-Bifurcation) dipin pada commit `e41481fae81c2e3c49841af0b1e27b8c14872fd8`, berlisensi MIT. `tSB.py` memiliki jalur CPU NumPy; jalur GPU tidak dipakai. Uji lintasan 12 langkah dengan nonzero field cocok setelah `h` penulis diberi bentuk kolom `(N,1)`, sesuai sumbu spin dan sampel. Source penulis, README, dan lisensinya disimpan di `author-code/`.

PDF dSB berlisensi CC BY 4.0; TESB dan FOG-QIEA mencantumkan CC BY-NC-ND 4.0 dan disimpan tanpa perubahan. Status manuskrip arXiv serta SimCIM mengikuti keterangan pada sumber, sebagaimana dicatat dalam source map. Salinan pengguna tetap dipertahankan.

## Praktik eksperimen dan integrasi

[Beiranvand, Hare dan Lucet (2017)](https://doi.org/10.1007/s11081-017-9366-1), manuskrip di `Journals/1709.08242v1.pdf`, menjadi rujukan pairing workload, batas resource setara, pemisahan tahap, serta pelaporan ketidakpastian.

[Lourenço, Martin dan Stützle — Iterated Local Search](https://arxiv.org/abs/math/0102188), manuskrip lengkap bagian 2.1 dan 2.4, menjadi rujukan struktur perturbation, improvement, dan acceptance yang modular. Adaptasi partner Round 5 ditentukan dari diagnosis seleksi standalone; sumber ini tidak membuktikan efektivitas hybrid baru.
