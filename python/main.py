import sys
import sqlite3
import os
import re
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QLabel, QLineEdit, QComboBox, 
                             QPushButton, QTableWidget, QTableWidgetItem, QMessageBox, QDialog)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap

class PropertyDialog(QDialog):
    def __init__(self, impurity_name, cas_number, db_path="nmr_impurities.sqlite", parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Tulajdonságok: {impurity_name}")
        self.resize(600, 400)
        
        # Fő elrendezés (Vízszintes: balra kép, jobbra adatok)
        main_layout = QHBoxLayout(self)
        
        # --- BAL OLDAL: 2D Szerkezeti kép ---
        left_layout = QVBoxLayout()
        self.image_label = QLabel("Nincs szerkezeti kép")
        self.image_label.setFixedSize(250, 250)
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setStyleSheet("border: 1px solid #ccc; background-color: #fafafa; border-radius: 4px;")
        
        props = self.fetch_properties(cas_number, db_path)
        
        if props and props.get('image_blob'):
            pixmap = QPixmap()
            pixmap.loadFromData(props['image_blob'])
            
            # 1. Kivágjuk a pixmap-ból a külső fehér margók egy részét (crop), 
            # hogy csak a belső, releváns molekula terület maradjon nagyobban:
            w = pixmap.width()
            h = pixmap.height()
            # Levágunk a szélekből 15%-ot, hogy "bezoomoljon" a molekulára
            margin_x = int(w * 0.12)
            margin_y = int(h * 0.12)
            cropped_pixmap = pixmap.copy(margin_x, margin_y, w - (2 * margin_x), h - (2 * margin_y))
            
            # 2. Nagyobbra skálázzuk (pl. 280x280-as méretre simított minőséggel)
            scaled_pixmap = cropped_pixmap.scaled(280, 280, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self.image_label.setPixmap(scaled_pixmap)
                        
        left_layout.addWidget(self.image_label)
        left_layout.addStretch()
        
        # --- JOBB OLDAL: Adatok egymás alatt ---
        right_layout = QVBoxLayout()
        
        formula = props.get('formula', '') if props else ''
        formula_html = f" <i>({formula})</i>" if formula else ""
        
        title_lbl = QLabel(f"<h2>{impurity_name}{formula_html}</h2>")
        title_lbl.setWordWrap(True)
        right_layout.addWidget(title_lbl)
        
        cas_disp = cas_number if cas_number else 'Not available'
        right_layout.addWidget(QLabel(f"<b>CAS number:</b> {cas_disp}"))
        right_layout.addWidget(QLabel("hr").__class__()) # Elválasztó helyett vonal vagy sima térköz
        
        if props:
            right_layout.addWidget(QLabel(f"<b>Formula:</b> {props.get('formula', 'N/A')}"))
            right_layout.addWidget(QLabel(f"<b>Melting point:</b> {props.get('melting_point', 'N/A')}"))
            right_layout.addWidget(QLabel(f"<b>Boiling point:</b> {props.get('boiling_point', 'N/A')}"))
            right_layout.addWidget(QLabel(f"<b>Density:</b> {props.get('density', 'N/A')}"))
            right_layout.addWidget(QLabel(f"<b>Flash point:</b> {props.get('flash_point', 'N/A')}"))
        else:
            right_layout.addWidget(QLabel("<i>No local properties saved for this compound.</i>"))
            
        right_layout.addStretch()
        
        # Bezárás gomb alulra
        btn_close = QPushButton("Close")
        btn_close.clicked.connect(self.accept)
        right_layout.addWidget(btn_close)
        
        # Panelek összeillesztése
        main_layout.addLayout(left_layout)
        main_layout.addLayout(right_layout)

    def fetch_properties(self, cas_number, db_path):
        if not cas_number:
            return None
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT formula, melting_point, boiling_point, density, flash_point, structure_image 
                FROM properties WHERE cas_number = ?
            """, (cas_number,))
            row = cursor.fetchone()
            if row:
                return {
                    "formula": row[0],
                    "melting_point": row[1],
                    "boiling_point": row[2],
                    "density": row[3],
                    "flash_point": row[4],
                    "image_blob": row[5]
                }
        return None

class NMRApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("NMR Chemical Shift Impurity Finder")
        self.resize(800, 500)
        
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
        
        # Control Panel Layout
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
        
        # Results Table Widget
        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["Impurity", "Atom Group", "Multiplicity", "Shift (ppm)"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        
        # Dupla kattintás esemény a tulajdonságok ablak megnyitásához
        self.table.doubleClicked.connect(self.open_properties)
        
        layout.addLayout(control_layout)
        layout.addWidget(self.table)
        
        hint_label = QLabel("<i>Tip: Double click any result to open the detailed properties window with the 2D structure and physicochemical data!</i>")
        layout.addWidget(hint_label)

    def load_solvents(self):
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT DISTINCT solvent FROM shifts ORDER BY solvent")
                solvents = [row[0] for row in cursor.fetchall()]
                
                for sol in solvents:
                    formatted_sol = self.to_subscript(sol)
                    self.solvent_combo.addItem(formatted_sol, sol)
                    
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
            item_imp.setData(Qt.ItemDataRole.UserRole, row_data[4]) # CAS szám elmentése
            self.table.setItem(row_idx, 0, item_imp)
            
            raw_group = str(row_data[1]) if row_data[1] else ""
            formatted_group = self.format_atom_group(raw_group)
            self.table.setItem(row_idx, 1, QTableWidgetItem(formatted_group))
            
            self.table.setItem(row_idx, 2, QTableWidgetItem(str(row_data[2]) if row_data[2] else "-"))
            self.table.setItem(row_idx, 3, QTableWidgetItem(str(row_data[3])))

    def open_properties(self, index):
        row = index.row()
        item = self.table.item(row, 0)
        if item:
            impurity_name = item.text()
            cas_number = item.data(Qt.ItemDataRole.UserRole)
            
            dialog = PropertyDialog(impurity_name, cas_number, self.db_path, self)
            dialog.exec()

    def help(self):
        help_text = (
            "NMR Chemical Shift Impurity Finder Help:\n\n"
            "1. Select the nucleus (¹H or ¹³C) from the dropdown.\n"
            "2. Choose the solvent from the list.\n"
            "3. Enter the target chemical shift in ppm (e.g., 1.55).\n"
            "4. Specify the tolerance (default is ±0.05 ppm).\n"
            "5. Click 'Search' to find matching impurities.\n\n"
            "💡 Double click any result to open the detailed properties window with the 2D structure and physicochemical data!"
        )
        QMessageBox.information(self, "Help", help_text)

    def about(self):
        about_text = (
            "NMR Chemical Shift Impurity Finder\n"
            "Version 1.2\n"
            "Developed by bsarmez@ttk\n\n"
            "data source:\n"
            "Gregory R. Fulmer, Alexander J. M. Miller, Nathaniel H. Sherden, Hugo E. Gottlieb, Abraham Nudelman, Brian M. Stoltz, John E. Bercaw, Karen I. Goldberg;\n" 
            "NMR Chemical Shifts of Trace Impurities: Common Laboratory Solvents, Organics, and Gases in Deuterated Solvents Relevant to the Organometallic Chemist.\n"
            "Organometallics 10 May 2010; 29 (9): 2176–2179.\n"
            "https://doi.org/10.1021/om100106e"
        )
        QMessageBox.information(self, "About", about_text)
    
    def format_atom_group(self, text):
        if not text:
            return ""
        parts = re.split(r'(\([^)]+\))', text)
        formatted_parts = []
        for part in parts:
            if part.startswith('(') and part.endswith(')'):
                formatted_parts.append(part)
            else:
                formatted_parts.append(self.to_subscript(part))
        return "".join(formatted_parts)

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

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = NMRApp()
    window.show()
    sys.exit(app.exec())