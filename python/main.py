import sys
import sqlite3
import os
import re
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QLabel, QLineEdit, QComboBox, 
                             QPushButton, QTableWidget, QTableWidgetItem, QMessageBox, QDialog, QHeaderView)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap

class PropertyDialog(QDialog):
    def __init__(self, impurity_name, cas_number, current_solvent, current_nucleus, db_path="nmr_impurities.sqlite", parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Properties & Details: {impurity_name}")
        self.resize(700, 480)
        
        self.impurity_name = impurity_name
        self.cas_number = cas_number
        self.solvent = current_solvent
        self.nucleus = current_nucleus
        self.db_path = db_path
        
        # Main layout with tighter margins and spacing
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(12, 12, 12, 12)
        main_layout.setSpacing(12)
        
        # --- LEFT SIDE: 2D Structure Image ---
        left_layout = QVBoxLayout()
        left_layout.setSpacing(4)
        
        self.image_label = QLabel("No structure image")
        self.image_label.setFixedSize(230, 230)
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setStyleSheet("border: 1px solid #ccc; background-color: #fafafa; border-radius: 4px;")
        
        props = self.fetch_properties()
        
        if props and props.get('image_blob'):
            pixmap = QPixmap()
            pixmap.loadFromData(props['image_blob'])
            w = pixmap.width()
            h = pixmap.height()
            margin_x = int(w * 0.12)
            margin_y = int(h * 0.12)
            cropped_pixmap = pixmap.copy(margin_x, margin_y, w - (2 * margin_x), h - (2 * margin_y))
            scaled_pixmap = cropped_pixmap.scaled(220, 220, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self.image_label.setPixmap(scaled_pixmap)
            
        left_layout.addWidget(self.image_label)
        left_layout.addStretch()
        
        # --- RIGHT SIDE: Properties + Shift List ---
        right_layout = QVBoxLayout()
        right_layout.setSpacing(6)
        
        # Format formula with proper subscripts (e.g., C2H6O -> C₂H₆O)
        raw_formula = props.get('formula', '') if props else ''
        formatted_formula = self.to_subscript(raw_formula) if raw_formula else ''
        formula_html = f" <i>({formatted_formula})</i>" if formatted_formula else ""
        
        title_lbl = QLabel(f"<h2>{impurity_name}{formula_html}</h2>")
        title_lbl.setWordWrap(True)
        right_layout.addWidget(title_lbl)
        
        cas_disp = cas_number if cas_number else 'Not specified'
        
        props_text = f"""
            <b>CAS Number:</b> {cas_disp}<br>
            <b>Molecular Formula:</b> {formatted_formula if formatted_formula else 'N/A'}<br>
            <b>Melting Point:</b> {props.get('melting_point', 'N/A') if props else 'N/A'}<br>
            <b>Boiling Point:</b> {props.get('boiling_point', 'N/A') if props else 'N/A'}<br>
            <b>Density:</b> {props.get('density', 'N/A') if props else 'N/A'}<br>
            <b>Flash Point:</b> {props.get('flash_point', 'N/A') if props else 'N/A'}
        """
        props_lbl = QLabel(props_text)
        right_layout.addWidget(props_lbl)
        
        # --- SHIFT TABLE SECTION ---
        formatted_nucleus = self.to_superscript(self.nucleus)
        formatted_solvent = self.to_subscript(self.solvent)
        nucleus_label_text = f"{formatted_nucleus} Shifts ({formatted_solvent}):"
        right_layout.addWidget(QLabel(f"<b>{nucleus_label_text}</b>"))
        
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
        
        # Close button at the bottom
        btn_close = QPushButton("Close")
        btn_close.clicked.connect(self.accept)
        right_layout.addWidget(btn_close)
        
        main_layout.addLayout(left_layout)
        main_layout.addLayout(right_layout)

    def fetch_properties(self):
        if not self.cas_number:
            return None
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT formula, melting_point, boiling_point, density, flash_point, structure_image 
                FROM properties WHERE cas_number = ?
            """, (self.cas_number,))
            row = cursor.fetchone()
            if row:
                return {
                    "formula": row[0], "melting_point": row[1], "boiling_point": row[2],
                    "density": row[3], "flash_point": row[4], "image_blob": row[5]
                }
        return None

    def load_shifts_to_table(self):
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            query = """
                SELECT atom_group, multiplicity, shift 
                FROM shifts 
                WHERE impurity = ? AND solvent = ? AND nucleus = ?
            """
            cursor.execute(query, (self.impurity_name, self.solvent, self.nucleus))
            rows = cursor.fetchall()
            
        self.shift_table.setRowCount(len(rows))
        for r_idx, r_data in enumerate(rows):
            raw_group = str(r_data[0] or "")
            formatted_group = self.format_atom_group(raw_group)
            
            if self.nucleus == "1H":
                self.shift_table.setItem(r_idx, 0, QTableWidgetItem(formatted_group))
                self.shift_table.setItem(r_idx, 1, QTableWidgetItem(str(r_data[1] or "-")))
                self.shift_table.setItem(r_idx, 2, QTableWidgetItem(str(r_data[2] or "")))
            else:
                self.shift_table.setItem(r_idx, 0, QTableWidgetItem(formatted_group))
                self.shift_table.setItem(r_idx, 1, QTableWidgetItem(str(r_data[2] or "")))
    
    def format_atom_group(self, text):
        if not text:
            return ""
        parts = re.split(r'(\([^)]+\))', text)
        return "".join([part if (part.startswith('(') and part.endswith(')')) else self.to_subscript(part) for part in parts])

    def to_subscript(self, text):
        if not text:
            return ""
        normal = "0123456789"
        subscript = "₀₁₂₃₄₅₆₇₈₉"
        return text.translate(str.maketrans(normal, subscript))
    
    def to_superscript(self, text):
        if not text:
            return ""
        normal = "0123456789"
        superscript = "⁰¹²³⁴⁵⁶⁷⁸⁹"
        return text.translate(str.maketrans(normal, superscript))
    
class NMRApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("NMR Chemical Shift Impurity Finder")
        self.resize(850, 520)
        
        self.db_path = "nmr_impurities.sqlite"
        
        if not os.path.exists(self.db_path):
            QMessageBox.critical(self, "Error", f"Database file '{self.db_path}' not found!\nPlease run the database creation script first.")
            sys.exit(1)
            
        self.init_ui()
        self.load_solvents()

    def init_ui(self):
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        layout = QVBoxLayout(main_widget)
        
        control_layout = QHBoxLayout()
        
        self.nucleus_combo = QComboBox()
        self.nucleus_combo.addItem(self.to_superscript("1") + "H", "1H")
        self.nucleus_combo.addItem(self.to_superscript("13") + "C", "13C")
        
        self.solvent_combo = QComboBox()
        
        self.shift_input = QLineEdit()
        self.shift_input.setPlaceholderText("e.g. 1.55")
        
        self.tolerance_input = QLineEdit()
        self.tolerance_input.setText("0.05")
        self.tolerance_input.setFixedWidth(55)
        
        self.search_btn = QPushButton("Search")
        self.search_btn.clicked.connect(self.search_db)
        
        self.help_btn = QPushButton("Help")
        self.help_btn.clicked.connect(self.help)
        
        self.about_btn = QPushButton("About")
        self.about_btn.clicked.connect(self.about)
        
        control_layout.addWidget(QLabel("Nucleus:"))
        control_layout.addWidget(self.nucleus_combo)
        control_layout.addWidget(QLabel("Solvent:"))
        control_layout.addWidget(self.solvent_combo)
        control_layout.addWidget(QLabel("Target PPM:"))
        control_layout.addWidget(self.shift_input)
        control_layout.addWidget(QLabel("±"))
        control_layout.addWidget(self.tolerance_input)
        control_layout.addWidget(self.search_btn)
        control_layout.addWidget(self.help_btn)
        control_layout.addWidget(self.about_btn)
        
        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["Impurity", "Atom Group", "Multiplicity", "Shift (ppm)"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        
        self.table.doubleClicked.connect(self.open_properties)
        
        layout.addLayout(control_layout)
        layout.addWidget(self.table)
        
        hint_label = QLabel("<i>Tip: Double-click any row to open detailed properties, 2D structure, and solvent-filtered shifts!</i>")
        layout.addWidget(hint_label)

    def load_solvents(self):
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT DISTINCT solvent FROM shifts ORDER BY solvent")
                solvents = [row[0] for row in cursor.fetchall()]
                for sol in solvents:
                    self.solvent_combo.addItem(self.to_subscript(sol), sol)
        except Exception as e:
            QMessageBox.critical(self, "Database Error", f"Failed to load solvents: {e}")

    def search_db(self):
        nucleus = self.nucleus_combo.currentData()
        solvent = self.solvent_combo.currentData()
        if not solvent:
            solvent = self.solvent_combo.currentText()
            
        shift_text = self.shift_input.text().replace(',', '.')
        tol_text = self.tolerance_input.text().replace(',', '.')
        
        if not shift_text:
            return
            
        try:
            target_shift = float(shift_text)
            tolerance = float(tol_text)
        except ValueError:
            QMessageBox.warning(self, "Invalid Input", "Please enter valid numeric values for shift and tolerance.")
            return
            
        query = """
            SELECT impurity, atom_group, multiplicity, shift, cas_number 
            FROM shifts 
            WHERE nucleus = ? AND solvent = ? AND impurity IS NOT NULL
              AND CAST(shift AS REAL) BETWEEN ? AND ?
            ORDER BY CAST(shift AS REAL) ASC
        """
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(query, (nucleus, solvent, target_shift - tolerance, target_shift + tolerance))
            results = cursor.fetchall()
            
        self.table.setRowCount(len(results))
        for row_idx, row_data in enumerate(results):
            item_imp = QTableWidgetItem(str(row_data[0]))
            item_imp.setData(Qt.ItemDataRole.UserRole, row_data[4])
            self.table.setItem(row_idx, 0, item_imp)
            
            raw_group = str(row_data[1]) if row_data[1] else ""
            self.table.setItem(row_idx, 1, QTableWidgetItem(self.format_atom_group(raw_group)))
            self.table.setItem(row_idx, 2, QTableWidgetItem(str(row_data[2]) if row_data[2] else "-"))
            self.table.setItem(row_idx, 3, QTableWidgetItem(str(row_data[3])))

    def open_properties(self, index):
        row = index.row()
        item = self.table.item(row, 0)
        if item:
            impurity_name = item.text()
            cas_number = item.data(Qt.ItemDataRole.UserRole)
            current_solvent = self.solvent_combo.currentData()
            current_nucleus = self.nucleus_combo.currentData()
            
            dialog = PropertyDialog(impurity_name, cas_number, current_solvent, current_nucleus, self.db_path, self)
            dialog.exec()

    def help(self):
        help_text = (
            "NMR Chemical Shift Impurity Finder Help:\n\n"
            "1. Select the nucleus (¹H or ¹³C) from the dropdown.\n"
            "2. Choose the solvent from the list.\n"
            "3. Enter the target chemical shift in ppm (e.g., 1.55).\n"
            "4. Specify the tolerance (default is ±0.05 ppm).\n"
            "5. Click 'Search' to find matching impurities.\n\n"
            "💡 Double-click any row to view its 2D structure, metric physical properties, and filtered shifts."
        )
        QMessageBox.information(self, "Help", help_text)

    def about(self):
        about_text = (
            "NMR Chemical Shift Impurity Finder\n"
            "Version 1.3\n"
            "Developed by bsarmez@ttk"
        )
        QMessageBox.information(self, "About", about_text)
    
    def format_atom_group(self, text):
        if not text:
            return ""
        parts = re.split(r'(\([^)]+\))', text)
        return "".join([part if (part.startswith('(') and part.endswith(')')) else self.to_subscript(part) for part in parts])

    def to_subscript(self, text):
        return text.translate(str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")) if text else ""

    def to_superscript(self, text):
        return text.translate(str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")) if text else ""

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = NMRApp()
    window.show()
    sys.exit(app.exec())