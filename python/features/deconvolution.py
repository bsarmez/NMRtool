import os
os.environ.setdefault("QT_API", "pyqt6")

import re
from dataclasses import dataclass, field
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QBrush
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
    QLineEdit, QPlainTextEdit, QPushButton, QTableWidget,
    QTableWidgetItem, QHeaderView, QMessageBox, QSpinBox, QTabWidget
)

from chem_utils import (
    format_atom_group, resolve_citation, parse_shift_bounds,
    to_subscript, to_superscript
)
from property_dialog import PropertyDialog


@dataclass
class SignalMatchDetail:
    atom_group: str
    multiplicity: str
    catalog_shift: str
    center: float
    matched_query: float | None = None
    delta_ppm: float | None = None

    @property
    def is_matched(self) -> bool:
        return self.matched_query is not None


@dataclass
class DeconvolutionCandidate:
    impurity: str
    cas_number: str
    solvent: str
    nucleus: str
    matched_count: int
    total_signals: int
    completeness: float
    mean_abs_error: float
    signals: list[SignalMatchDetail] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)

    @property
    def summary_label(self) -> str:
        pct = round(self.completeness * 100)
        return f"Matched {self.matched_count}/{self.total_signals} signals of {self.impurity} ({pct}%)"

    @property
    def matched_queries(self) -> list[float]:
        return [s.matched_query for s in self.signals if s.matched_query is not None]


def parse_peak_list(raw_text: str) -> list[float]:
    """Extract numeric chemical shifts (ppm) from comma-, space-, semicolon-, or newline-separated text."""
    if not raw_text or not raw_text.strip():
        return []

    text = raw_text.strip()
    # Support European decimal commas when separated by newlines/semicolons/tabs (e.g. "3,72\n1,85")
    if "." not in text and re.search(r"\d,\d", text) and not re.search(r",\s+", text):
        text = re.sub(r"(\d),(\d)", r"\1.\2", text)

    tokens = re.findall(r"[-+]?\d+(?:\.\d+)?", text)
    peaks: list[float] = []
    for tok in tokens:
        try:
            val = float(tok)
        except ValueError:
            continue
        if -50.0 <= val <= 400.0:
            if not any(abs(val - existing) < 1e-4 for existing in peaks):
                peaks.append(val)
    return peaks


def deconvolve_shifts(
    shift_rows: list[dict],
    query_peaks: list[float],
    nucleus: str,
    solvent: str,
    tolerance: float,
    min_matches: int = 1,
) -> tuple[list[DeconvolutionCandidate], list[float]]:
    """
    Score and rank candidate impurities by signal completeness (m / M signals matched).

    Each row in `shift_rows` should contain keys:
      impurity, cas_number, solvent, nucleus, atom_group, multiplicity, shift, source
    Returns (ranked_candidates, unexplained_query_peaks).
    """
    if not query_peaks:
        return [], []

    dedup_tol = 0.03 if nucleus == "1H" else 0.30
    grouped: dict[str, dict] = {}

    for row in shift_rows:
        if row.get("nucleus") != nucleus or row.get("solvent") != solvent:
            continue
        bounds = parse_shift_bounds(row.get("shift"))
        if bounds is None:
            continue
        center = (bounds[0] + bounds[1]) / 2.0
        imp = str(row.get("impurity") or "").strip()
        if not imp:
            continue

        entry = grouped.setdefault(
            imp,
            {
                "impurity": imp,
                "cas_number": str(row.get("cas_number") or ""),
                "signals": [],
                "sources": [],
            },
        )
        if not entry["cas_number"] and row.get("cas_number"):
            entry["cas_number"] = str(row["cas_number"])

        src_short = resolve_citation(row.get("source"))["short"]
        if src_short not in entry["sources"]:
            entry["sources"].append(src_short)

        # Deduplicate identical resonances if an impurity appears in both Fulmer 2010 and Babij 2016
        atom_norm = re.sub(r"\s+", "", str(row.get("atom_group") or "")).lower()
        is_dup = any(
            abs(existing["center"] - center) <= dedup_tol
            and (not atom_norm or not existing["atom_norm"] or atom_norm == existing["atom_norm"])
            for existing in entry["signals"]
        )
        if not is_dup:
            entry["signals"].append(
                {
                    "atom_group": str(row.get("atom_group") or ""),
                    "atom_norm": atom_norm,
                    "multiplicity": str(row.get("multiplicity") or "-"),
                    "shift": str(row.get("shift") or ""),
                    "bounds": bounds,
                    "center": center,
                }
            )

    candidates: list[DeconvolutionCandidate] = []
    explained_queries: set[int] = set()

    for imp, data in grouped.items():
        sigs = sorted(data["signals"], key=lambda s: s["center"], reverse=True)
        total_signals = len(sigs)
        if total_signals == 0:
            continue

        details: list[SignalMatchDetail] = []
        matched_count = 0
        abs_errors: list[float] = []

        for s in sigs:
            low, high = s["bounds"]
            center = s["center"]
            matching_indices = [
                idx for idx, q in enumerate(query_peaks)
                if (low - tolerance) <= q <= (high + tolerance)
            ]
            if matching_indices:
                best_idx = min(matching_indices, key=lambda idx: abs(query_peaks[idx] - center))
                best_q = query_peaks[best_idx]
                delta = best_q - center
                matched_count += 1
                abs_errors.append(abs(delta))
                for idx in matching_indices:
                    explained_queries.add(idx)
                details.append(
                    SignalMatchDetail(
                        atom_group=s["atom_group"],
                        multiplicity=s["multiplicity"],
                        catalog_shift=s["shift"],
                        center=center,
                        matched_query=best_q,
                        delta_ppm=delta,
                    )
                )
            else:
                details.append(
                    SignalMatchDetail(
                        atom_group=s["atom_group"],
                        multiplicity=s["multiplicity"],
                        catalog_shift=s["shift"],
                        center=center,
                    )
                )

        if matched_count >= min_matches:
            completeness = matched_count / total_signals
            mean_err = sum(abs_errors) / len(abs_errors) if abs_errors else 999.0
            candidates.append(
                DeconvolutionCandidate(
                    impurity=imp,
                    cas_number=data["cas_number"],
                    solvent=solvent,
                    nucleus=nucleus,
                    matched_count=matched_count,
                    total_signals=total_signals,
                    completeness=completeness,
                    mean_abs_error=mean_err,
                    signals=details,
                    sources=data["sources"],
                )
            )

    # Sort: highest completeness ratio -> highest matched signal count -> lowest mean |Δδ|
    candidates.sort(
        key=lambda c: (-round(c.completeness, 6), -c.matched_count, c.mean_abs_error, c.impurity.lower())
    )
    unexplained = [q for idx, q in enumerate(query_peaks) if idx not in explained_queries]
    return candidates, unexplained


class SpectrumDeconvolutionWidget(QWidget):
    """Multi-Peak Spectrum Deconvolution Search tab widget."""
    candidateSelected = pyqtSignal(object)

    def __init__(self, shift_rows: list[dict] | None = None, parent=None):
        super().__init__(parent)
        self.shift_rows: list[dict] = shift_rows or []
        self._candidates: list[DeconvolutionCandidate] = []

        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        # --- TOP FILTER CONTROLS ---
        top_bar = QHBoxLayout()

        top_bar.addWidget(QLabel("<b>Nucleus:</b>"))
        self.nuc_combo = QComboBox()
        self.nuc_combo.addItem(to_superscript("1") + "H", "1H")
        self.nuc_combo.addItem(to_superscript("13") + "C", "13C")
        self.nuc_combo.currentIndexChanged.connect(self._on_nucleus_changed)
        top_bar.addWidget(self.nuc_combo)

        top_bar.addSpacing(8)
        top_bar.addWidget(QLabel("<b>Solvent:</b>"))
        self.solv_combo = QComboBox()
        top_bar.addWidget(self.solv_combo)

        top_bar.addSpacing(8)
        top_bar.addWidget(QLabel("<b>Tolerance (± ppm):</b>"))
        self.tol_edit = QLineEdit("0.05")
        self.tol_edit.setFixedWidth(65)
        top_bar.addWidget(self.tol_edit)

        top_bar.addSpacing(8)
        top_bar.addWidget(QLabel("<b>Min signals:</b>"))
        self.min_sig_spin = QSpinBox()
        self.min_sig_spin.setRange(1, 20)
        self.min_sig_spin.setValue(1)
        top_bar.addWidget(self.min_sig_spin)

        top_bar.addStretch()
        layout.addLayout(top_bar)

        # --- MULTILINE PEAK LIST INPUT ---
        lbl_prompt = QLabel(
            "<b>Unassigned Peak List (ppm):</b> "
            "<span style='color:#57606a;'>Paste comma-, space-, or newline-separated chemical shifts</span>"
        )
        layout.addWidget(lbl_prompt)

        self.peak_input = QPlainTextEdit()
        self.peak_input.setPlaceholderText("e.g.\n7.26, 3.72, 1.85, 1.26, 0.88")
        self.peak_input.setFixedHeight(78)
        self.peak_input.textChanged.connect(self._update_parsed_preview)
        layout.addWidget(self.peak_input)

        action_bar = QHBoxLayout()
        self.lbl_parsed = QLabel("Parsed peaks: none")
        self.lbl_parsed.setStyleSheet("color: #57606a; font-size: 11px;")
        action_bar.addWidget(self.lbl_parsed, stretch=1)

        btn_clear = QPushButton("Clear")
        btn_clear.clicked.connect(self._clear_all)
        action_bar.addWidget(btn_clear)

        self.btn_deconvolve = QPushButton("Deconvolve Spectrum")
        self.btn_deconvolve.setStyleSheet(
            "QPushButton { background-color: #1f4e78; color: white; font-weight: bold; padding: 6px 14px; border-radius: 4px; }"
            "QPushButton:hover { background-color: #163a5a; }"
        )
        self.btn_deconvolve.clicked.connect(self.run_deconvolution)
        action_bar.addWidget(self.btn_deconvolve)
        layout.addLayout(action_bar)

        # --- SUMMARY STATUS BAR ---
        self.lbl_summary = QLabel("Paste an unassigned peak list above and click Deconvolve Spectrum.")
        self.lbl_summary.setWordWrap(True)
        self.lbl_summary.setStyleSheet(
            "background-color: #f4f6f9; border: 1px solid #d0d7de; border-radius: 4px; padding: 6px 8px; font-size: 11px;"
        )
        layout.addWidget(self.lbl_summary)

        # --- RANKED CANDIDATE TABLE ---
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["Impurity", "Completeness", "Mean |Δδ| (ppm)", "Signal-by-Signal Breakdown", "Source"]
        )
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.table.cellDoubleClicked.connect(self._on_row_activated)
        layout.addWidget(self.table, stretch=1)

        hint_label = QLabel(
            "<i>Tip: Double-click any candidate row to view its 2D structure, properties, and simulated NMR spectrum with matched signals highlighted.</i>"
        )
        layout.addWidget(hint_label)

        if self.shift_rows:
            self.set_shift_rows(self.shift_rows)

    def set_shift_rows(self, shift_rows: list[dict]):
        self.shift_rows = shift_rows
        self.solv_combo.clear()
        solvents = sorted({r["solvent"] for r in shift_rows if r.get("solvent")})
        for sol in solvents:
            self.solv_combo.addItem(to_subscript(sol), sol)

    def _on_nucleus_changed(self):
        nuc = self.nuc_combo.currentData() or "1H"
        cur = self.tol_edit.text().strip()
        if nuc == "13C" and cur == "0.05":
            self.tol_edit.setText("0.50")
        elif nuc == "1H" and cur == "0.50":
            self.tol_edit.setText("0.05")

    def _update_parsed_preview(self):
        peaks = parse_peak_list(self.peak_input.toPlainText())
        if not peaks:
            self.lbl_parsed.setText("Parsed peaks: none")
        else:
            formatted = ", ".join(f"{p:.2f}" for p in peaks)
            self.lbl_parsed.setText(f"Parsed {len(peaks)} peak(s): {formatted} ppm")

    def _clear_all(self):
        self.peak_input.clear()
        self._candidates = []
        self.table.setRowCount(0)
        self.lbl_summary.setText("Paste an unassigned peak list above and click Deconvolve Spectrum.")

    def run_deconvolution(self):
        peaks = parse_peak_list(self.peak_input.toPlainText())
        if not peaks:
            QMessageBox.warning(self, "No Peaks", "Please enter at least one numeric chemical shift (ppm).")
            return
        try:
            tol = float(self.tol_edit.text().replace(",", "."))
        except ValueError:
            QMessageBox.warning(self, "Invalid Tolerance", "Please enter a valid numeric tolerance.")
            return

        nuc = self.nuc_combo.currentData() or "1H"
        solv = self.solv_combo.currentData() or self.solv_combo.currentText()
        min_m = self.min_sig_spin.value()

        candidates, unexplained = deconvolve_shifts(
            self.shift_rows, peaks, nuc, solv, tol, min_matches=min_m
        )
        self._candidates = candidates

        nuc_disp = (to_superscript("1") + "H") if nuc == "1H" else (to_superscript("13") + "C")
        unexp_str = (
            "All queried peaks matched ≥1 candidate."
            if not unexplained
            else "Unexplained peaks: " + ", ".join(f"{u:.2f} ppm" for u in unexplained)
        )
        self.lbl_summary.setText(
            f"<b>{len(candidates)} candidate impurity(ies)</b> ranked across {len(peaks)} input peak(s) "
            f"in {to_subscript(solv)} ({nuc_disp}, ±{tol:.2f} ppm)  |  {unexp_str}"
        )

        self.table.setRowCount(len(candidates))
        for row_idx, cand in enumerate(candidates):
            pct = round(cand.completeness * 100)
            comp_text = f"Matched {cand.matched_count}/{cand.total_signals} ({pct}%)"

            breakdown_parts = []
            for s in cand.signals:
                grp = format_atom_group(s.atom_group) if s.atom_group else "Signal"
                if s.is_matched:
                    breakdown_parts.append(
                        f"✓ {grp} ({s.catalog_shift} → {s.matched_query:.2f}, Δ{s.delta_ppm:+.2f})"
                    )
                else:
                    breakdown_parts.append(f"✗ {grp} ({s.catalog_shift})")

            imp_item = QTableWidgetItem(cand.impurity)
            font = imp_item.font()
            font.setBold(True)
            imp_item.setFont(font)

            comp_item = QTableWidgetItem(comp_text)
            if pct == 100:
                comp_item.setBackground(QBrush(QColor("#dafbe1")))
                comp_item.setForeground(QBrush(QColor("#116329")))
            elif pct >= 50:
                comp_item.setBackground(QBrush(QColor("#ddf4ff")))
                comp_item.setForeground(QBrush(QColor("#0969da")))

            err_item = QTableWidgetItem(f"{cand.mean_abs_error:.3f}")
            err_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            brk_item = QTableWidgetItem("   |   ".join(breakdown_parts))
            src_item = QTableWidgetItem(", ".join(cand.sources))

            self.table.setItem(row_idx, 0, imp_item)
            self.table.setItem(row_idx, 1, comp_item)
            self.table.setItem(row_idx, 2, err_item)
            self.table.setItem(row_idx, 3, brk_item)
            self.table.setItem(row_idx, 4, src_item)

    def _on_row_activated(self, row: int, _col: int):
        if 0 <= row < len(self._candidates):
            self.candidateSelected.emit(self._candidates[row])


def _load_catalog_from_db(db) -> list[dict]:
    """Read all (solvent, nucleus) shift records via NMRDatabase public methods."""
    shift_rows: list[dict] = []
    for sol in db.get_solvents():
        for nuc in ("1H", "13C"):
            for row_data in db.search_shifts(nuc, sol, 100.0, 500.0):
                shift_rows.append(
                    {
                        "impurity": row_data[0],
                        "atom_group": row_data[1] if len(row_data) > 1 else "",
                        "multiplicity": row_data[2] if len(row_data) > 2 else "-",
                        "shift": row_data[3] if len(row_data) > 3 else "",
                        "cas_number": row_data[4] if len(row_data) > 4 else "",
                        "source": row_data[5] if len(row_data) > 5 else "",
                        "solvent": sol,
                        "nucleus": nuc,
                    }
                )
    return shift_rows


def register(app) -> None:
    """Feature plugin entry point discovered by features.register_all_features(app)."""
    shift_rows = _load_catalog_from_db(app.db)
    widget = SpectrumDeconvolutionWidget(shift_rows=shift_rows, parent=app)

    def _open_candidate_dialog(cand: DeconvolutionCandidate):
        matched_list = cand.matched_queries
        try:
            dialog = PropertyDialog(
                impurity_name=cand.impurity,
                cas_number=cand.cas_number,
                current_solvent=cand.solvent,
                current_nucleus=cand.nucleus,
                db=app.db,
                searched_shift=matched_list,
                parent=app,
            )
        except TypeError:
            fallback_shift = matched_list[0] if matched_list else None
            dialog = PropertyDialog(
                impurity_name=cand.impurity,
                cas_number=cand.cas_number,
                current_solvent=cand.solvent,
                current_nucleus=cand.nucleus,
                db=app.db,
                searched_shift=fallback_shift,
                parent=app,
            )
        dialog.exec()

    widget.candidateSelected.connect(_open_candidate_dialog)
    app.deconv_widget = widget

    # Attach to app's QTabWidget (or wrap existing central widget into a QTabWidget automatically)
    if hasattr(app, "add_feature_tab"):
        app.add_feature_tab(widget, "Multi-Peak Deconvolution")
    elif hasattr(app, "tabs") and isinstance(app.tabs, QTabWidget):
        app.tabs.addTab(widget, "Multi-Peak Deconvolution")
    else:
        existing_central = app.takeCentralWidget()
        tabs = QTabWidget(app)
        if existing_central is not None:
            tabs.addTab(existing_central, "Single Shift Search")
        tabs.addTab(widget, "Multi-Peak Deconvolution")
        app.tabs = tabs
        app.setCentralWidget(tabs)
