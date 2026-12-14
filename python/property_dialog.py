from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap, QImage
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView
)
from chem_utils import format_atom_group, to_subscript, to_superscript, CITATIONS, resolve_citation

from database import NMRDatabase
from spectrum_viewer import NMRSpectrumDialog

def _prepare_structure_pixmap(
    image_blob: bytes, target_size: int = 220, pad_ratio: float = 0.08
) -> QPixmap:
    pixmap = QPixmap()
    pixmap.loadFromData(image_blob)
    if pixmap.isNull():
        return pixmap

    img = pixmap.toImage().convertToFormat(QImage.Format.Format_ARGB32)
    w, h = img.width(), img.height()

    min_x, min_y = w, h
    max_x, max_y = -1, -1

    for y in range(0, h, 2):
        for x in range(0, w, 2):
            c = img.pixelColor(x, y)
            if c.alpha() > 20 and (c.red() < 245 or c.green() < 245 or c.blue() < 245):
                if x < min_x:
                    min_x = x
                if x > max_x:
                    max_x = x
                if y < min_y:
                    min_y = y
                if y > max_y:
                    max_y = y

    if max_x >= min_x and max_y >= min_y:
        box_w = max_x - min_x + 2
        box_h = max_y - min_y + 2
        pad = max(12, int(max(box_w, box_h) * pad_ratio))

        crop_w = min(w, max(box_w + 2 * pad, min(w, target_size)))
        crop_h = min(h, max(box_h + 2 * pad, min(h, target_size)))

        cx = (min_x + max_x + 2) // 2
        cy = (min_y + max_y + 2) // 2

        x0 = max(0, min(w - crop_w, cx - crop_w // 2))
        y0 = max(0, min(h - crop_h, cy - crop_h // 2))
        cropped = pixmap.copy(x0, y0, crop_w, crop_h)
    else:
        cropped = pixmap

    return cropped.scaled(
        target_size,
        target_size,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )

class PropertyDialog(QDialog):
    def __init__(
        self,
        impurity_name: str,
        cas_number: str | None,
        current_solvent: str,
        current_nucleus: str,
        db: NMRDatabase,
        searched_shift: float | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle(f"Properties & Details: {impurity_name}")
        self.resize(700, 520)

        self.impurity_name = impurity_name
        self.cas_number = cas_number
        self.solvent = current_solvent
        self.nucleus = current_nucleus
        self.db = db
        self.searched_shift = searched_shift
        self.shifts = []

        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(12, 12, 12, 12)
        main_layout.setSpacing(12)

        # --- LEFT SIDE: 2D Structure Image ---
        left_layout = QVBoxLayout()
        left_layout.setSpacing(4)

        self.image_label = QLabel("No structure image")
        self.image_label.setFixedSize(230, 230)
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setStyleSheet(
            "border: 1px solid #ccc; background-color: #fafafa; border-radius: 4px;"
        )

        props = self.db.get_properties(self.cas_number)
        self.structure_pixmap = None

        if props and props.get("image_blob"):
            scaled = _prepare_structure_pixmap(props["image_blob"], target_size=220)
            if not scaled.isNull():
                self.image_label.setPixmap(scaled)
                self.structure_pixmap = scaled

        left_layout.addWidget(self.image_label)
        left_layout.addStretch()

        # --- RIGHT SIDE: Properties + Shift List ---
        right_layout = QVBoxLayout()
        right_layout.setSpacing(6)

        raw_formula = props.get("formula", "") if props else ""
        formatted_formula = to_subscript(raw_formula) if raw_formula else ""
        formula_html = f" <i>({formatted_formula})</i>" if formatted_formula else ""

        title_lbl = QLabel(f"<h2>{impurity_name}{formula_html}</h2>")
        title_lbl.setWordWrap(True)
        right_layout.addWidget(title_lbl)

        cas_disp = cas_number if cas_number else "Not specified"
        props_text = f"""
            <b>CAS Number:</b> {cas_disp}<br>
            <b>Molecular Formula:</b> {formatted_formula if formatted_formula else 'N/A'}<br>
            <b>Melting Point:</b> {props.get('melting_point', 'N/A') if props else 'N/A'}<br>
            <b>Boiling Point:</b> {props.get('boiling_point', 'N/A') if props else 'N/A'}<br>
            <b>Density:</b> {props.get('density', 'N/A') if props else 'N/A'}<br>
            <b>Flash Point:</b> {props.get('flash_point', 'N/A') if props else 'N/A'}
        """
        right_layout.addWidget(QLabel(props_text))

        # --- SHIFT TABLE SECTION ---
        header_text = f"{to_superscript(self.nucleus)} Shifts ({to_subscript(self.solvent)}):"
        right_layout.addWidget(QLabel(f"<b>{header_text}</b>"))

        self.shift_table = QTableWidget()
        self.shift_table.setColumnCount(3 if self.nucleus == "1H" else 2)
        if self.nucleus == "1H":
            self.shift_table.setHorizontalHeaderLabels(["Atom Group", "Multiplicity", "Shift (ppm)"])
        else:
            self.shift_table.setHorizontalHeaderLabels(["Atom Group", "Shift (ppm)"])

        self.shift_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.shift_table.setMaximumHeight(130)
        self.load_shifts_to_table()
        right_layout.addWidget(self.shift_table)

        # --- DYNAMIC ACS REFERENCE FOOTER ---
        unique_refs = list(dict.fromkeys(
            resolve_citation(row[3] if len(row) >= 4 else None)["acs_html"]
            for row in self.shifts
        ))
        if not unique_refs:
            unique_refs = [CITATIONS["fulmer2010"]["acs_html"]]

        header_word = "References:" if len(unique_refs) > 1 else "Reference:"
        self.citation_label = QLabel(f"<b>{header_word}</b> " + "<br>".join(unique_refs))
        self.citation_label.setWordWrap(True)
        self.citation_label.setOpenExternalLinks(True)
        self.citation_label.setStyleSheet("color: #57606a; font-size: 11px; margin-top: 2px;")
        right_layout.addWidget(self.citation_label)

        btn_show_spectra = QPushButton("Show NMR Spectra")
        btn_show_spectra.setEnabled(bool(self.shifts))
        btn_show_spectra.clicked.connect(
            lambda: NMRSpectrumDialog(
                self.impurity_name,
                self.solvent,
                self.nucleus,
                self.shifts,
                target_shift=self.searched_shift,
                structure_pixmap=self.structure_pixmap,
                formula=raw_formula,
                cas_number=self.cas_number or "",
                parent=self,
            ).exec()
        )

        btn_close = QPushButton("Close")
        btn_close.clicked.connect(self.accept)

        button_row = QHBoxLayout()
        button_row.addWidget(btn_show_spectra)
        button_row.addWidget(btn_close)
        right_layout.addLayout(button_row)

        main_layout.addLayout(left_layout)
        main_layout.addLayout(right_layout)

    def load_shifts_to_table(self):
        self.shifts = self.db.get_impurity_shifts(self.impurity_name, self.solvent, self.nucleus)
        self.shift_table.setRowCount(len(self.shifts))

        for r_idx, r_data in enumerate(self.shifts):
            formatted_group = format_atom_group(str(r_data[0] or ""))
            if self.nucleus == "1H":
                self.shift_table.setItem(r_idx, 0, QTableWidgetItem(formatted_group))
                self.shift_table.setItem(r_idx, 1, QTableWidgetItem(str(r_data[1] or "-")))
                self.shift_table.setItem(r_idx, 2, QTableWidgetItem(str(r_data[2] or "")))
            else:
                self.shift_table.setItem(r_idx, 0, QTableWidgetItem(formatted_group))
                self.shift_table.setItem(r_idx, 1, QTableWidgetItem(str(r_data[2] or "")))