"""User Guide & PRD TM6110 Mathematical Formulation Reference Page."""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QLabel, QScrollArea, QVBoxLayout, QWidget

from simres_app.ui.theme import TEXT_PRIMARY, TEXT_SECONDARY, mono_font
from simres_app.ui.widgets.primitives import PageHeader, SectionPanel


class GuidePage(QWidget):
    """Plain technical reference for workflow, equations, units, and backend improvements."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.header = PageHeader(
            "User Guide & Mathematical Formulation",
            "Referensi operasional aplikasi dan formulasi numerik 3-fasa black-oil berdasarkan PRD TM6110.",
        )
        root.addWidget(self.header)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        w = QWidget()
        body = QVBoxLayout(w)
        body.setContentsMargins(24, 18, 24, 24)
        body.setSpacing(14)

        sections = [
            (
                "1. Alur Kerja Cepat (Quick Workflow)",
                "Overview -> Grid & Initial -> Fluid PVT -> Rock & Kr -> 3D Wells -> Solver -> Run -> Results 3D -> Validation",
                (
                    "1) Di halaman Overview, pilih salah satu preset (PRD 5x5, PRD 25x25, atau High-Res 50x50) atau buka file proyek JSON.\n"
                    "2) Atur dimensi grid (mendukung hingga 50x50 = 2.500 blok), properti batuan, kondisi awal, dan kondisi batas di Grid & Initial.\n"
                    "3) Periksa atau edit tabel PVT (atau impor CSV / generate PVT sintetik Lampiran C) di halaman Fluid PVT.\n"
                    "4) Sesuaikan parameter kurva Corey 2-fasa dan Stone Model II 3-fasa di halaman Rock & Kr.\n"
                    "5) Tempatkan satu atau beberapa sumur Producer/Injector (Fixed Rate atau Peaceman BHP) langsung dengan klik sel pada penampil 3D.\n"
                    "6) Pilih metode solver (Full Newton-Raphson atau Quasi-Newton LU Reuse) dan kontrol time step di halaman Solver.\n"
                    "7) Jalankan simulasi di Simulation Run, lalu eksplorasi peta 3D/2D animasi dan forecast di Results 3D serta diagnostik di Validation."
                ),
            ),
            (
                "2. Formulasi Konservasi Massa 3-Fasa Fully Implicit (M13 - M14)",
                "Variabel utama per blok: [p, Sw, Sg] dengan penutup So = 1 - Sw - Sg.",
                (
                    "Konvensi tanda: aliran masuk ke blok positif; q > 0 injeksi, q < 0 produksi.\n"
                    "  R_o,n = sum_l T_o,ln (p_l - p_n) + q_o,n - [(Vp So / Bo)^k - (Vp So / Bo)^n] / dt\n"
                    "  R_w,n = sum_l T_w,ln (p_w,l - p_w,n) + q_w,n - [(Vp Sw / Bw)^k - (Vp Sw / Bw)^n] / dt\n"
                    "  R_g,n = sum_l [T_g,ln (p_g,l - p_g,n) + (T_o Rso)_ln (p_l - p_n)] + q_g,n + Rso_n q_o,n\n"
                    "          - [(Vp (Sg/Bg + Rso So/Bo))^k - (...)^n] / dt\n\n"
                    "Normalisasi residual tak berdimensi (M17):\n"
                    "  r_hat_p,n = R_p,n * dt / (Vp / B_p)_n^n   [fraksi volume pori]"
                ),
            ),
            (
                "3. Transmisibilitas, PVT, Corey & Stone Model II (M4 - M9)",
                "Satuan lapangan: ft, mD, psia, cP, rb, STB, scf, hari.",
                (
                    "Volume pori (M4):  Vb = dx * dy * h [ft3],  Vp_ref = Vb * phi / 5.615 [rb],  Vp(p) = Vp_ref * exp(cr * (p - p_ref))\n"
                    "PVT Sintetik Lampiran C (M5-M6):\n"
                    "  Bo(p) = 1.20 * exp(-1e-5 * (p - 3000))  [rb/STB]\n"
                    "  Bw(p) = 1.00 * exp(-3e-6 * (p - 3000))  [rb/STB]\n"
                    "  Bg(p) = 0.00504 * z * T / p             [rb/scf], z = 0.9, T = 640 R\n"
                    "  Interpolasi linear ketat antar titik tabel; tekanan di luar rentang ditolak (PvtRangeError).\n\n"
                    "Permeabilitas Relatif (M7):\n"
                    "  Corey 2-fasa: krw(Sw), krow(Sw), krg(Sg), krog(Sg) dengan saturasi ternormalisasi terjepit [0, 1].\n"
                    "  Stone Model II: kro = max(0, krocw * [(krow/krocw + krw)*(krog/krocw + krg) - (krw + krg)]).\n\n"
                    "Faktor Geometri & Transmisibilitas Hulu (M8-M9):\n"
                    "  G_ln = 2 * 0.001127 / (L1/(A1 k1) + L2/(A2 k2))   [rb.cP/(hari.psi)]\n"
                    "  T_p  = G_ln * (kr_p / (mu_p B_p))_hulu"
                ),
            ),
            (
                "4. Peningkatan Backend & Visualisasi pada Edisi Desktop PyQt6",
                "Dirancang khusus agar 100% kompatibel dengan PRD namun jauh lebih cepat dan lengkap.",
                (
                    "- Vectorized 5-Color Sparse Jacobian: perakitan CSC tanpa nested loop Python + reuse cache akumulasi level n; grid 50x50 (7.500 unknowns) selesai dalam hitungan detik.\n"
                    "- Dual Nonlinear Solver: Full Newton-Raphson (PRD) dan Quasi-Newton (LU Reuse) yang dapat dibandingkan secara langsung.\n"
                    "- Multi-Well & Peaceman BHP Control: mendukung banyak sumur Producer/Injector baik Fixed Rate maupun BHP Peaceman.\n"
                    "- High-Performance 3D Grid Viewer: proyeksi ortografik vectorized NumPy + analytical painter's order + O(1) click hit-testing untuk 50x50 pada 60 FPS.\n"
                    "- Verifikasi Lengkap Terintegrasi: Neraca Massa (M20), Simetri Jacobian (B2), Benchmark Analitik Theis/Thiem (B1), dan IMPES Cross-Check."
                ),
            ),
        ]

        for title, sub, text in sections:
            panel = SectionPanel(title, sub)
            lbl = QLabel(text)
            lbl.setFont(mono_font(8.8))
            lbl.setStyleSheet(f"color: {TEXT_PRIMARY}; background: transparent;")
            lbl.setWordWrap(True)
            lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            panel.body.addWidget(lbl)
            body.addWidget(panel)

        body.addStretch(1)
        scroll.setWidget(w)
        root.addWidget(scroll, 1)
