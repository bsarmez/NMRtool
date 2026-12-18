import os
os.environ.setdefault("QT_API", "pyqt6")

import math
import re
import numpy as np
import matplotlib
matplotlib.use("QtAgg")

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QSpinBox,
    QPushButton, QCheckBox, QFrame, QFileDialog, QMessageBox
)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

from chem_utils import CITATIONS, resolve_citation, parse_shift_bounds
from theme import (
    ThemeManager,
    apply_windows_titlebar_theme,
    get_theme_manager,
    prepare_structure_pixmap,
    to_mpl_color,
)


# Common deuterated NMR solvent residual shifts (1H ppm, 13C ppm, 13C multiplicity)
RESIDUAL_SOLVENTS = {
    "CDCl3": (7.26, 77.16, "t"),
    "DMSO-d6": (2.50, 39.52, "sept"),
    "(CD3)2SO": (2.50, 39.52, "sept"),
    "CD3OD": (3.31, 49.00, "sept"),
    "D2O": (4.79, None, None),
    "C6D6": (7.16, 128.06, "t"),
    "CD3CN": (1.94, 1.32, "sept"),
    "(CD3)2CO": (2.05, 29.84, "sept"),
    "Acetone-d6": (2.05, 29.84, "sept"),
    "THF-d8": (3.58, 67.57, "quint"),
    "CD2Cl2": (5.32, 53.84, "t"),
    "Toluene-d8": (2.08, 20.43, "sept"),
}


class NMRSpectrumDialog(QDialog):
    """Interactive simulated 1D NMR spectrum dialog with live light/dark theming."""

    def __init__(
        self,
        impurity_name: str,
        solvent: str,
        nucleus: str,
        shifts: list,
        target_shift: float | None = None,
        structure_pixmap: QPixmap | None = None,
        formula: str = "",
        cas_number: str = "",
        parent=None,
        theme_manager: ThemeManager | None = None,
    ):
        super().__init__(parent)
        self.theme_manager = theme_manager or get_theme_manager()
        self._palette = self.theme_manager.palette
        self._img_lbl: QLabel | None = None

        self.impurity_name = impurity_name
        self.solvent = solvent
        self.nucleus = nucleus
        self.shifts = shifts
        self.target_shift = target_shift
        self.structure_pixmap = structure_pixmap
        self.formula = formula
        self.cas_number = cas_number

        self._default_xlim = None
        self._default_ylim = None
        self._pan_start_x = None
        self._zoom_start_x = None
        self._zoom_span = None
        self._peak_artists = []

        disp_nuc = self._to_superscript(nucleus)
        disp_solv = self._to_subscript(solvent)
        self.setWindowTitle(f"Simulated {disp_nuc} NMR Spectrum — {impurity_name} ({disp_solv})")
        self.resize(1040, 575)

        outer_layout = QVBoxLayout(self)
        outer_layout.setSpacing(6)

        # --- TOP CONTROL BAR ---
        ctrl_layout = QHBoxLayout()

        ctrl_layout.addWidget(QLabel("<b>Spectrometer (MHz):</b>"))
        self.freq_spin = QSpinBox()
        self.freq_spin.setRange(60, 1200)
        self.freq_spin.setValue(400)
        self.freq_spin.setSingleStep(100)
        self.freq_spin.setToolTip(
            "Adjust spectrometer field strength (affects multiplet J-splitting in ppm)"
        )
        self.freq_spin.valueChanged.connect(self.plot_spectrum)
        ctrl_layout.addWidget(self.freq_spin)

        if nucleus != "1H":
            self.freq_spin.setEnabled(False)

        ctrl_layout.addSpacing(12)

        self.chk_solvent = QCheckBox("Overlay Residual Solvent")
        self.chk_solvent.setChecked(False)
        self.chk_solvent.setEnabled(self._lookup_residual_solvent() is not None)
        self.chk_solvent.stateChanged.connect(self.plot_spectrum)
        ctrl_layout.addWidget(self.chk_solvent)

        ctrl_layout.addStretch()

        btn_save = QPushButton("Save PNG")
        btn_save.setToolTip("Export current spectrum view as a high-resolution PNG")
        btn_save.clicked.connect(self.save_spectrum_image)
        ctrl_layout.addWidget(btn_save)

        btn_reset = QPushButton("Reset Zoom")
        btn_reset.setToolTip("Reset ppm axis to full spectral window (or double-click plot)")
        btn_reset.clicked.connect(self.reset_zoom)
        ctrl_layout.addWidget(btn_reset)

        outer_layout.addLayout(ctrl_layout)

        # --- MIDDLE SPLIT: LEFT SPECTRUM CANVAS + RIGHT STRUCTURE CARD ---
        content_layout = QHBoxLayout()
        content_layout.setSpacing(10)

        self.figure = Figure(figsize=(8.2, 4.6), dpi=100, facecolor=self._palette["canvas-bg"])
        self.canvas = FigureCanvas(self.figure)
        self.canvas.setStyleSheet(f"background-color: {self._palette['canvas-bg']};")
        self.canvas.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        content_layout.addWidget(self.canvas, stretch=1)

        if self.structure_pixmap is not None and not self.structure_pixmap.isNull():
            struct_card = QFrame()
            struct_card.setObjectName("structCard")
            struct_card.setFixedWidth(235)
            card_layout = QVBoxLayout(struct_card)
            card_layout.setContentsMargins(10, 10, 10, 10)
            card_layout.setSpacing(6)

            hdr = QLabel("<b>Chemical Structure</b>")
            hdr.setObjectName("structHeader")
            hdr.setAlignment(Qt.AlignmentFlag.AlignCenter)
            card_layout.addWidget(hdr)

            self._img_lbl = QLabel()
            self._img_lbl.setObjectName("structImage")
            self._img_lbl.setFixedSize(210, 210)
            self._img_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            # Always render from the raw, un-inverted pixmap so dark mode never double-inverts
            self._update_structure_pixmap()
            card_layout.addWidget(self._img_lbl)

            sub_formula = self._to_subscript(self.formula) if self.formula else ""
            meta_lines = [f"<b>{self.impurity_name}</b>"]
            if sub_formula:
                meta_lines.append(f"Formula: {sub_formula}")
            if self.cas_number:
                meta_lines.append(f"CAS: {self.cas_number}")
            meta_lines.append(f"Solvent: {disp_solv}")

            meta_lbl = QLabel("<br>".join(meta_lines))
            meta_lbl.setObjectName("structMeta")
            meta_lbl.setWordWrap(True)
            meta_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            card_layout.addWidget(meta_lbl)
            card_layout.addStretch()

            content_layout.addWidget(struct_card)

        outer_layout.addLayout(content_layout, stretch=1)

        # --- INTERACTIVE STATUS READOUT BAR ---
        status_frame = QFrame()
        status_frame.setObjectName("statusStrip")
        status_layout = QHBoxLayout(status_frame)
        status_layout.setContentsMargins(8, 4, 8, 4)

        self.lbl_cursor = QLabel("Cursor: — ppm")
        self.lbl_cursor.setObjectName("cursorReadout")
        self.lbl_hint = QLabel(
            "Left-drag: Zoom region  |  Scroll: Zoom cursor  |  Right-drag: Pan  |  Double-click: Reset"
        )
        self.lbl_hint.setObjectName("gestureHint")

        status_layout.addWidget(self.lbl_cursor)
        status_layout.addStretch()
        status_layout.addWidget(self.lbl_hint)
        outer_layout.addWidget(status_frame)

        # --- DYNAMIC ACS REFERENCE FOOTER ---
        unique_refs = list(dict.fromkeys(
            resolve_citation(row[3] if len(row) >= 4 else None)["acs_html"]
            for row in self.shifts
        ))
        if not unique_refs:
            unique_refs = [CITATIONS["fulmer2010"]["acs_html"]]

        header_word = "References:" if len(unique_refs) > 1 else "Reference:"
        self.citation_label = QLabel(f"<b>{header_word}</b> " + "<br>".join(unique_refs))
        self.citation_label.setObjectName("citationStrip")
        self.citation_label.setWordWrap(True)
        self.citation_label.setOpenExternalLinks(True)
        outer_layout.addWidget(self.citation_label)

        # --- BOTTOM CLOSE BUTTON ---
        btn_close = QPushButton("Close")
        btn_close.clicked.connect(self.accept)
        outer_layout.addWidget(btn_close)

        # Connect interactive Matplotlib canvas events
        self.canvas.mpl_connect("scroll_event", self._on_scroll)
        self.canvas.mpl_connect("motion_notify_event", self._on_mouse_move)
        self.canvas.mpl_connect("button_press_event", self._on_button_press)
        self.canvas.mpl_connect("button_release_event", self._on_button_release)

        self.plot_spectrum()
        self.theme_manager.theme_changed.connect(self._on_theme_changed)

    # ------------------------------------------------------------------
    # Theme Lifecycle & Structure Pixmap Adaptation
    # ------------------------------------------------------------------
    def showEvent(self, event) -> None:
        """Apply native Windows dark/light titlebar styling once the dialog HWND exists."""
        super().showEvent(event)
        apply_windows_titlebar_theme(self, self.theme_manager.is_dark)

    def done(self, result: int) -> None:
        """Disconnect theme listener safely whether closed via Accept, Reject, Esc, or X."""
        try:
            self.theme_manager.theme_changed.disconnect(self._on_theme_changed)
        except (TypeError, RuntimeError):
            pass
        super().done(result)

    def _update_structure_pixmap(self) -> None:
        """Scale the raw structure image and apply CSS-matched dark-mode inversion/blend."""
        if self._img_lbl is None or self.structure_pixmap is None or self.structure_pixmap.isNull():
            return
        scaled = self.structure_pixmap.scaled(
            200, 200,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        themed = prepare_structure_pixmap(scaled, self._palette, self.theme_manager.is_dark)
        self._img_lbl.setPixmap(themed)

    def _on_theme_changed(self, mode: str, palette: dict[str, str]) -> None:
        """Re-theme the plot and structure card live while preserving any active zoom window."""
        self._palette = palette
        prev_xlim = None
        prev_ylim = None
        if self.figure.axes:
            ax = self.figure.axes[0]
            prev_xlim = ax.get_xlim()
            prev_ylim = ax.get_ylim()

        # Detect whether the user zoomed or panned away from the default full window
        is_zoomed = (
            prev_xlim is not None
            and self._default_xlim is not None
            and (
                abs(prev_xlim[0] - self._default_xlim[0]) > 1e-6
                or abs(prev_xlim[1] - self._default_xlim[1]) > 1e-6
            )
        )

        self._update_structure_pixmap()
        self.plot_spectrum()

        if is_zoomed and self.figure.axes:
            ax = self.figure.axes[0]
            ax.set_xlim(prev_xlim)
            ax.set_ylim(prev_ylim)
            self.canvas.draw_idle()

        apply_windows_titlebar_theme(self, mode == "dark")

    # ------------------------------------------------------------------
    # Chemical Formatting & Multiplet Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _to_subscript(text: str) -> str:
        if not text:
            return ""
        return text.translate(str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉"))

    @staticmethod
    def _to_superscript(text: str) -> str:
        if not text:
            return ""
        return text.translate(str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹"))

    @classmethod
    def _format_atom_group(cls, text: str) -> str:
        if not text:
            return ""
        parts = re.split(r"(\([^)]+\))", text)
        return "".join(
            part if (part.startswith("(") and part.endswith(")")) else cls._to_subscript(part)
            for part in parts
        )

    @staticmethod
    def _parse_shift_value(shift_raw) -> float | None:
        bounds = parse_shift_bounds(shift_raw)
        if bounds is None:
            return None
        return (bounds[0] + bounds[1]) / 2.0

    @staticmethod
    def _infer_proton_count(atom_group: str) -> int:
        no_parens = re.sub(r"\([^)]+\)", "", atom_group)
        clean = no_parens.translate(str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789"))
        match = re.search(r"H(\d+)", clean)
        if match:
            return int(match.group(1))
        if "H" in clean:
            return 1
        return 1

    @classmethod
    def _synthesize_multiplet(
        cls,
        mult: str,
        default_j_hz: float = 7.0,
        range_span_ppm: float = 0.0,
        freq_mhz: float = 400.0,
    ) -> list[tuple[float, float]]:
        """Parse 'd, 7.0', 'dd, 7.6, 1.8', 'br s', 'app t', etc. into (offset_ppm, weight) pairs."""
        raw = (mult or "s").strip().lower()
        cleaned = re.sub(r"\b(app(?:arent)?|br(?:oad)?|obsc(?:ured)?)\b\.?", " ", raw)
        cleaned = re.sub(r"\bhz\b", " ", cleaned).strip()

        j_values = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", cleaned)]
        code_match = re.match(r"([a-z]+)", cleaned)
        code = code_match.group(1) if code_match else "s"

        word_to_n = {
            "s": [1], "singlet": [1],
            "d": [2], "doublet": [2],
            "t": [3], "triplet": [3],
            "q": [4], "quartet": [4],
            "quint": [5], "pent": [5], "quintet": [5], "pentet": [5],
            "sext": [6], "sextet": [6],
            "sept": [7], "septet": [7],
            "oct": [8], "octet": [8],
            "non": [9], "nonet": [9],
            "m": [-1], "multiplet": [-1],
        }

        if code in word_to_n:
            n_list = word_to_n[code]
        elif all(ch in "dtq" for ch in code):
            letter_map = {"d": 2, "t": 3, "q": 4}
            n_list = [letter_map[ch] for ch in code]
        else:
            n_list = [1]

        if n_list == [-1]:
            weights = [1, 2, 3, 2, 1]
            tot = sum(weights)
            step_ppm = (range_span_ppm / 4.0) if range_span_ppm > 0.02 else (
                (j_values[0] if j_values else default_j_hz) / freq_mhz
            )
            return [((i - 2.0) * step_ppm, w / tot) for i, w in enumerate(weights)]

        lines: list[tuple[float, float]] = [(0.0, 1.0)]
        for step_idx, n_lines in enumerate(n_list):
            if n_lines <= 1:
                continue
            j_hz = (
                j_values[step_idx]
                if step_idx < len(j_values)
                else (j_values[-1] if j_values else default_j_hz)
            )
            j_ppm = j_hz / freq_mhz
            pascal = [math.comb(n_lines - 1, k) for k in range(n_lines)]
            tot_p = sum(pascal)
            next_lines: list[tuple[float, float]] = []
            for base_ppm, base_w in lines:
                for k, p_w in enumerate(pascal):
                    offset = base_ppm + (k - (n_lines - 1) / 2.0) * j_ppm
                    next_lines.append((offset, base_w * (p_w / tot_p)))
            lines = next_lines

        return lines

    def _lookup_residual_solvent(self):
        norm = self.solvent.strip()
        for key, vals in RESIDUAL_SOLVENTS.items():
            if key.lower() == norm.lower():
                return vals
        return None

    def _is_matched_peak(self, center: float, is_proton: bool) -> bool:
        if self.target_shift is None:
            return False
        tol = 0.05 if is_proton else 0.5
        return abs(center - self.target_shift) <= tol

    # ------------------------------------------------------------------
    # Spectrum Synthesis & Plotting
    # ------------------------------------------------------------------
    def plot_spectrum(self) -> None:
        """Synthesize Lorentzian peaks, place non-overlapping labels, and render with theme tokens."""
        p = self._palette
        self.figure.clear()
        self.figure.set_facecolor(p["canvas-bg"])
        self.canvas.setStyleSheet(f"background-color: {p['canvas-bg']};")
        self._peak_artists.clear()
        self._zoom_span = None

        ax = self.figure.add_subplot(111)
        ax.set_facecolor(p["canvas-plot-bg"])

        is_proton = (self.nucleus == "1H")
        x_min, x_max = (-0.5, 11.5) if is_proton else (-5.0, 215.0)

        freq_mhz = self.freq_spin.value()
        fwhm = (1.4 / freq_mhz) if is_proton else 0.14
        gamma = fwhm / 2.0

        valid_peaks = []
        for row in self.shifts:
            raw_group = str(row[0] or "")
            disp_group = self._format_atom_group(raw_group)
            mult = str(row[1] or "s").strip()
            bounds = parse_shift_bounds(row[2])
            if bounds is None:
                continue
            center = (bounds[0] + bounds[1]) / 2.0
            span_ppm = bounds[1] - bounds[0]

            if center < x_min + 0.5:
                x_min = math.floor(center - 1.0)
            if center > x_max - 0.5:
                x_max = math.ceil(center + 1.0)

            integral = self._infer_proton_count(raw_group) if is_proton else 1
            lines = (
                self._synthesize_multiplet(mult, range_span_ppm=span_ppm, freq_mhz=freq_mhz)
                if is_proton
                else [(0.0, 1.0)]
            )
            is_broad = is_proton and ("br" in mult.lower())
            is_match = self._is_matched_peak(center, is_proton)
            valid_peaks.append((center, disp_group, mult, integral, lines, is_broad, is_match))

        if self.target_shift is not None and any(pk[6] for pk in valid_peaks):
            closest_idx = min(
                range(len(valid_peaks)),
                key=lambda i: abs(valid_peaks[i][0] - self.target_shift),
            )
            valid_peaks = [
                (c, dg, m, integ, lns, br, i == closest_idx)
                for i, (c, dg, m, integ, lns, br, _) in enumerate(valid_peaks)
            ]

        valid_peaks.sort(key=lambda pk: pk[0], reverse=True)

        x = np.linspace(x_min, x_max, 16000)
        y_other = np.zeros_like(x)
        y_match = np.zeros_like(x)

        for center, disp_group, mult, integral, lines, is_broad, is_match in valid_peaks:
            target_array = y_match if is_match else y_other
            peak_gamma = gamma * (2.2 if is_broad else 1.0)
            for offset_ppm, weight in lines:
                pos = center + offset_ppm
                amp = integral * weight
                target_array += amp * (peak_gamma ** 2) / ((x - pos) ** 2 + peak_gamma ** 2)

        if self.chk_solvent.isChecked():
            res_info = self._lookup_residual_solvent()
            if res_info:
                solv_shift = res_info[0] if is_proton else res_info[1]
                solv_mult = "s" if is_proton else (res_info[2] or "s")
                if solv_shift is not None:
                    solv_lines = self._synthesize_multiplet(
                        solv_mult,
                        default_j_hz=7.0 if is_proton else (0.02 * freq_mhz),
                        freq_mhz=freq_mhz,
                    )
                    y_solv = np.zeros_like(x)
                    for offset_ppm, weight in solv_lines:
                        pos = solv_shift + offset_ppm
                        y_solv += 0.35 * weight * (gamma ** 2) / ((x - pos) ** 2 + gamma ** 2)
                    solv_color = to_mpl_color(p["canvas-solvent"])
                    ax.plot(
                        x, y_solv,
                        color=solv_color, linestyle=":", linewidth=1.1,
                        label=f"Residual {self._to_subscript(self.solvent)}",
                    )
                    ax.fill_between(x, y_solv, color=solv_color, alpha=0.10)

        has_match = bool(np.max(y_match) > 0)

        trace_color = to_mpl_color(p["canvas-trace"])
        trace_fill = to_mpl_color(p["canvas-trace-fill"])
        match_color = to_mpl_color(p["canvas-match"])
        match_fill = to_mpl_color(p["canvas-match-fill"])

        ax.plot(x, y_other, color=trace_color, linewidth=1.2, label="Impurity signals")
        ax.fill_between(x, y_other, color=trace_fill)

        if has_match:
            ax.plot(
                x,
                y_match,
                color=match_color,
                linewidth=1.6,
                label=f"Matched signal (~{self.target_shift:.2f} ppm)",
            )
            ax.fill_between(x, y_match, color=match_fill)

        y_total = y_other + y_match
        y_top = float(np.max(y_total)) if np.max(y_total) > 0 else 1.0
        y_lim_top = y_top * 1.42

        # Compute true local peak height across each multiplet's full line span
        enriched_peaks = []
        for center, disp_group, mult, integral, lines, is_broad, is_match in valid_peaks:
            half_span = max((abs(off) for off, _ in lines), default=0.0) + 3.0 * gamma
            span_mask = (x >= center - half_span) & (x <= center + half_span)
            if np.any(span_mask):
                peak_h = float(np.max(y_total[span_mask]))
            else:
                peak_h = float(y_total[int(np.argmin(np.abs(x - center)))])
            enriched_peaks.append((center, disp_group, mult, integral, peak_h, is_match))

        # Place tallest peaks first so dominant singlets claim prime positions
        enriched_peaks.sort(key=lambda pk: pk[4], reverse=True)

        placed_boxes: list[tuple[float, float, float, float]] = []
        ppm_span = max(abs(x_max - x_min), 1e-6)
        box_h = 0.085 * y_lim_top
        gap_y = 0.018 * y_lim_top
        max_box_top = y_lim_top

        for center, disp_group, mult, integral, peak_h, is_match in enriched_peaks:
            if is_proton:
                mult_str = f"{mult}, {integral}H" if mult and mult != "-" else f"{integral}H"
                header = f"{disp_group} ({mult_str})" if disp_group else f"({mult_str})"
            else:
                header = disp_group if disp_group else "C"

            label_text = f"{header}\n{center:.2f} ppm"

            max_chars = max(len(header), len(f"{center:.2f} ppm"))
            box_w = (max_chars * 0.0095 + 0.028) * ppm_span
            half_w = box_w * 0.52

            # Ensure box clears the entire spectrum trace underneath its horizontal footprint
            under_mask = (x >= center - half_w) & (x <= center + half_w)
            under_peak_h = float(np.max(y_total[under_mask])) if np.any(under_mask) else peak_h

            box_y0 = max(peak_h, under_peak_h) + 0.045 * y_lim_top
            box_y1 = box_y0 + box_h
            box_x0 = center - half_w
            box_x1 = center + half_w

            # Bump upward until clear of all previously placed label boxes
            moved = True
            while moved:
                moved = False
                for px0, py0, px1, py1 in placed_boxes:
                    if box_x0 < px1 and box_x1 > px0 and box_y0 < py1 and box_y1 > py0:
                        box_y0 = py1 + gap_y
                        box_y1 = box_y0 + box_h
                        moved = True

            placed_boxes.append((box_x0, box_y0, box_x1, box_y1))
            if box_y1 > max_box_top:
                max_box_top = box_y1

            box_edge = to_mpl_color(
                p["canvas-match-label-border"] if is_match else p["canvas-label-border"]
            )
            box_face = to_mpl_color(
                p["canvas-match-label-bg"] if is_match else p["canvas-label-bg"]
            )
            txt_color = to_mpl_color(
                p["canvas-match-label-text"] if is_match else p["canvas-label-text"]
            )

            ann = ax.annotate(
                label_text,
                xy=(center, peak_h),
                xytext=(center, box_y0),
                ha="center",
                va="bottom",
                fontsize=8.5,
                fontweight="bold" if is_match else "normal",
                color=txt_color,
                bbox=dict(
                    boxstyle="round,pad=0.25",
                    fc=box_face,
                    ec=box_edge,
                    lw=1.1 if is_match else 0.7,
                    alpha=0.94,
                ),
                arrowprops=dict(
                    arrowstyle="-",
                    color=box_edge,
                    lw=0.8,
                    shrinkA=0,
                    shrinkB=2,
                ),
            )
            self._peak_artists.append((center, disp_group, mult, integral, ann, is_match))

        for center, _, _, _, _, is_match in enriched_peaks:
            ax.plot(
                [center, center],
                [-0.025 * y_top, 0.0],
                color=match_color if is_match else trace_color,
                linewidth=1.2,
            )

        ax.set_xlim(x_max, x_min)
        ax.set_ylim(-0.04 * y_top, max(y_lim_top, max_box_top + 0.06 * y_top))

        disp_nuc = self._to_superscript(self.nucleus)
        disp_solv = self._to_subscript(self.solvent)
        axis_title_color = to_mpl_color(p["canvas-axis-title"])
        axis_color = to_mpl_color(p["canvas-axis"])
        tick_color = to_mpl_color(p["canvas-tick"])

        ax.set_xlabel(
            f"Chemical Shift, δ ({disp_nuc}, ppm)",
            fontweight="bold",
            fontsize=10,
            color=axis_title_color,
        )
        ax.set_ylabel("Relative Intensity", fontsize=9, color=axis_title_color)
        ax.set_title(
            f"{self.impurity_name} — Simulated {disp_nuc} NMR in {disp_solv}",
            fontweight="bold",
            fontsize=11,
            pad=10,
            color=axis_title_color,
        )

        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.spines["left"].set_color(axis_color)
        ax.spines["bottom"].set_color(axis_color)
        ax.minorticks_on()
        ax.tick_params(axis="both", which="both", colors=tick_color)
        ax.grid(axis="x", linestyle="--", color=to_mpl_color(p["canvas-grid"]), alpha=0.9)

        if has_match or self.chk_solvent.isChecked():
            leg = ax.legend(
                loc="upper left",
                frameon=True,
                fontsize=8,
                facecolor=to_mpl_color(p["surface"]),
                edgecolor=to_mpl_color(p["border-canvas"]),
                framealpha=0.92,
            )
            for leg_txt in leg.get_texts():
                leg_txt.set_color(to_mpl_color(p["text"]))

        self._default_xlim = ax.get_xlim()
        self._default_ylim = ax.get_ylim()

        self.figure.tight_layout()
        self.canvas.draw()

    # ------------------------------------------------------------------
    # Interactive Mouse Handlers (Left-Drag Region Zoom, Scroll, Pan)
    # ------------------------------------------------------------------
    def save_spectrum_image(self) -> None:
        """Save the active Matplotlib spectrum figure as PNG or SVG."""
        default_name = f"{self.impurity_name}_{self.nucleus}_{self.solvent}.png".replace(" ", "_")
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Save Spectrum Image", default_name, "PNG Image (*.png);;SVG Vector (*.svg)"
        )
        if not file_path:
            return
        try:
            self.figure.savefig(file_path, dpi=300, bbox_inches="tight")
        except Exception as exc:
            QMessageBox.warning(self, "Export Failed", f"Could not save image:\n{exc}")

    def reset_zoom(self) -> None:
        """Restore the full initial ppm and intensity limits."""
        if not self.figure.axes or self._default_xlim is None:
            return
        ax = self.figure.axes[0]
        ax.set_xlim(self._default_xlim)
        ax.set_ylim(self._default_ylim)
        self.canvas.draw_idle()

    def _on_scroll(self, event) -> None:
        if event.inaxes is None or event.xdata is None:
            return
        ax = event.inaxes
        cur_left, cur_right = ax.get_xlim()
        scale = 0.80 if event.button == "up" else 1.25

        cursor_x = event.xdata
        new_left = cursor_x + (cur_left - cursor_x) * scale
        new_right = cursor_x + (cur_right - cursor_x) * scale
        ax.set_xlim(new_left, new_right)
        self.canvas.draw_idle()

    def _on_button_press(self, event) -> None:
        if event.inaxes is None or event.xdata is None:
            return
        if event.dblclick:
            self._zoom_start_x = None
            if self._zoom_span is not None:
                self._zoom_span.remove()
                self._zoom_span = None
            self.reset_zoom()
            return

        if event.button == 1:
            self._zoom_start_x = event.xdata
            if self._zoom_span is not None:
                self._zoom_span.remove()
            self._zoom_span = event.inaxes.axvspan(
                event.xdata,
                event.xdata,
                facecolor=to_mpl_color(self._palette["canvas-zoom-fill"]),
                edgecolor=to_mpl_color(self._palette["canvas-zoom-border"]),
                linewidth=1.0,
                zorder=10,
            )
            self.canvas.draw_idle()
        elif event.button == 3:
            self._pan_start_x = event.xdata

    def _on_button_release(self, event) -> None:
        if event.button == 1 and self._zoom_start_x is not None:
            if self._zoom_span is not None:
                self._zoom_span.remove()
                self._zoom_span = None

            if event.inaxes is not None and event.xdata is not None:
                ax = event.inaxes
                x0, x1 = self._zoom_start_x, event.xdata
                cur_left, cur_right = ax.get_xlim()
                min_span = abs(cur_left - cur_right) * 0.005

                if abs(x1 - x0) > min_span:
                    ax.set_xlim(max(x0, x1), min(x0, x1))

            self._zoom_start_x = None
            self.canvas.draw_idle()

        elif event.button == 3:
            self._pan_start_x = None

    def _on_mouse_move(self, event) -> None:
        if event.inaxes is None or event.xdata is None:
            self.lbl_cursor.setText("Cursor: — ppm")
            return

        ax = event.inaxes
        ppm = event.xdata
        freq_mhz = (
            self.freq_spin.value()
            if self.nucleus == "1H"
            else (self.freq_spin.value() * 0.25145)
        )
        hz = ppm * freq_mhz

        if self._zoom_start_x is not None and event.button == 1:
            if self._zoom_span is not None:
                self._zoom_span.remove()
            self._zoom_span = ax.axvspan(
                self._zoom_start_x,
                ppm,
                facecolor=to_mpl_color(self._palette["canvas-zoom-fill"]),
                edgecolor=to_mpl_color(self._palette["canvas-zoom-border"]),
                linewidth=1.0,
                zorder=10,
            )
            lo, hi = min(self._zoom_start_x, ppm), max(self._zoom_start_x, ppm)
            self.lbl_cursor.setText(f"Zoom range: {hi:6.2f} → {lo:6.2f} ppm (Δ = {hi - lo:.2f} ppm)")
            self.canvas.draw_idle()
            return

        if self._pan_start_x is not None and event.button == 3:
            dx = self._pan_start_x - ppm
            cur_left, cur_right = ax.get_xlim()
            ax.set_xlim(cur_left + dx, cur_right + dx)
            self.canvas.draw_idle()

        left, right = ax.get_xlim()
        hover_thresh = abs(left - right) * 0.018
        hovered_desc = ""
        needs_redraw = False

        for center, disp_group, mult, integral, ann, is_match in self._peak_artists:
            is_near = abs(ppm - center) <= hover_thresh
            bbox = ann.get_bbox_patch()
            target_lw = 2.0 if is_near else (1.1 if is_match else 0.7)
            if bbox and bbox.get_linewidth() != target_lw:
                bbox.set_linewidth(target_lw)
                needs_redraw = True
            if is_near:
                if self.nucleus == "1H":
                    hovered_desc = (
                        f"  |  Signal: {disp_group} ({mult}, {integral}H) @ {center:.2f} ppm"
                    )
                else:
                    hovered_desc = f"  |  Signal: {disp_group} @ {center:.2f} ppm"

        self.lbl_cursor.setText(f"Cursor: {ppm:6.2f} ppm ({hz:7.1f} Hz){hovered_desc}")
        if needs_redraw:
            self.canvas.draw_idle()