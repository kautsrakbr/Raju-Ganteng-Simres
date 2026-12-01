# SIMRES Neon Web dan Desktop

Aplikasi desktop simulator reservoir black-oil 3 fasa (*fully implicit*, Newton-Raphson & Quasi-Newton) yang dibangun dengan **Python + PyQt6**, berangkat dari seluruh formulasi **PRD TM6110** dan ditingkatkan pada sisi arsitektur backend (mendukung grid hingga **50×50 / 2.500 blok / 7.500 unknowns** secara cepat) serta antarmuka desktop bertema pelangi neon bergradasi dengan latar biru gelap, navigasi kiri, dan tipografi `Bahnschrift` + `Cascadia Mono`.

Versi web menampilkan hasil tiga preset yang dihitung oleh solver Python yang sama. Dashboard web memiliki peta grid interaktif, riwayat tekanan sumur, slider waktu, dan parodi iklan neon yang sengaja ramai. Semua nama dan promo iklan adalah **fiktif**. Tidak ada taruhan, transaksi, pendaftaran, atau tautan ke operator luar.

Versi desktop PyQt6 kini memakai gradien pelangi neon di dashboard dan penampil 3D. Iklan parodi berwarna berbeda muncul di atas dashboard, dengan gambar dan nama seperti Naga Emas, Juragan 99, Bebek Sultan, dan Bakso Meteor. Tombol X berpindah acak ke kiri dan kanan sebanyak tiga kali sebelum dapat diklik. Bila iklan dibiarkan selama 5 detik, iklan berikutnya muncul 5 detik kemudian pada posisi acak tanpa menutup iklan lama. Menutup iklan sebelum 5 detik mengosongkan semua pop-up dan memberi jeda 10 detik tanpa iklan sebelum satu iklan baru muncul.

![Tampilan desktop PyQt6](desktop-preview.png)

![Penampil 3D PyQt6](desktop-grid-preview.png)

![Tampilan web dengan iklan dummy bertumpuk](web/preview-stacked.png)

## Menjalankan Versi Web

```powershell
python web/generate_data.py
python -m http.server 8765 --directory web/dist
```

Buka `http://127.0.0.1:8765/` di browser. Berkas `web/dist/simdata.json` sudah disertakan agar halaman langsung berjalan. Jalankan `generate_data.py` bila solver atau preset berubah. Dashboard web memakai hasil preset yang telah dihitung, sedangkan aplikasi desktop mendukung pengeditan model dan menjalankan simulasi baru.

Pop-up iklan pertama muncul sesaat setelah halaman dimuat. Bila belum ditutup dalam 5 detik, pop-up tersebut menjadwalkan iklan baru 5 detik kemudian. Iklan lama tetap terbuka sehingga jumlah iklan bertambah dan setiap iklan baru muncul pada posisi acak. Tombol X menghindar tiga kali dengan animasi ke posisi acak, lalu bisa diklik. Menutup iklan sebelum 5 detik mengosongkan semua pop-up dan menyembunyikan elemen iklan lain selama 10 detik. Sesudah itu, satu pop-up baru muncul dan siklus berlanjut.

## Menjalankan Aplikasi

```powershell
python main.py
```

## Menjalankan Uji Verifikasi (Backend + GUI Offscreen)

```powershell
python -m unittest tests/test_engine.py tests/test_gui_smoke.py -v
```

## Struktur Proyek

- `main.py` — entry point aplikasi desktop PyQt6.
- `simres_app/core/` — engine numerik inti:
  - `models.py` — konfigurasi proyek, preset (PRD 5×5, PRD 25×25, High-Res 50×50), validasi pre-run, dan loader JSON (native maupun PRD asli).
  - `pvt.py` — M5 & M6: tabel PVT 3 fasa, interpolasi linear ketat (`PvtRangeError`), dan generator sintetik Lampiran C PRD.
  - `relperm.py` — M7: kurva 2-fasa Corey dan 3-fasa Stone Model II (+ opsi tekanan kapiler).
  - `grid.py` — M2, M3, M4: grid terstruktur hingga 50×50+, konektivitas 5-titik vectorized, dan volume pori batuan $V_p(p)$.
  - `physics.py` — M8–M14: transmisibilitas harmonik, mobilitas hulu, multi-sumur (Fixed Rate & Peaceman BHP), batas no-flow/constant-pressure, inventori OIP/WIP/GIP, dan residual 3 fasa fully implicit.
  - `solver.py` — M15–M20: Jacobian sparse 5-warna ter-vektorisasi, Full Newton-Raphson & Quasi-Newton (LU reuse), diagnostik simetri Jacobian (B2), kontrol time step adaptif, dan neraca massa kumulatif.
  - `benchmarks.py` — M12 benchmark analitik Theis & Thiem (B1) serta cek silang IMPES independen.
- `simres_app/ui/` — antarmuka PyQt6 bertema pelangi neon bergradasi dengan *collapsible left navigation rail*, penampil grid 3D/2D berkecepatan tinggi untuk 50×50, grafik ilmiah interaktif, inspektor Jacobian, dan seluruh halaman alur simulasi.
- `data/` — tabel PVT Lampiran C PRD (`pvt_table.csv`).
- `tests/` — uji regresi numerik dan smoke test GUI PyQt6.
