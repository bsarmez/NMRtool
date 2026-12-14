from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView
)
from chem_utils import format_atom_group, to_subscript, to_superscript
from database import NMRDatabase
from spectrum_viewer import NMRSpectrumDialog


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
        self.resize(700, 480)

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
            pixmap = QPixmap()
            pixmap.loadFromData(props["image_blob"])
            w, h = pixmap.width(), pixmap.height()
            margin_x, margin_y = int(w * 0.12), int(h * 0.12)
            cropped = pixmap.copy(margin_x, margin_y, w - 2 * margin_x, h - 2 * margin_y)
            scaled = cropped.scaled(
                220, 220,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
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