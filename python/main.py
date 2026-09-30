import sys
import sqlite3
import os
import re
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QLabel, QLineEdit, QComboBox, 
                             QPushButton, QTableWidget, QTableWidgetItem, QMessageBox)
from PyQt6.QtCore import Qt

class NMRApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("NMR Chemical Shift Impurity Finder")
        self.resize(750, 500)
        
        # Database path
        self.db_path = "nmr_impurities.sqlite"
        
        if not os.path.exists(self.db_path):
            QMessageBox.critical(self, "Error", f"Database file '{self.db_path}' not found!\nPlease run the database creation script first.")
            sys.exit(1)
            
        # Initialize User Interface
        self.init_ui()
        self.load_solvents()

    def init_ui(self):
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        layout = QVBoxLayout(main_widget)
        
        # Control Panel Layout
        control_layout = QHBoxLayout()
        
        # Nucleus Selection with Superscript (e.g., ¹H, ¹³C)
        self.nucleus_combo = QComboBox()
        self.nucleus_combo.addItem(self.to_superscript("1") + "H", "1H")
        self.nucleus_combo.addItem(self.to_superscript("13") + "C", "13C")
        
        # Solvent Selection
        self.solvent_combo = QComboBox()
        
        # Target PPM Input
        self.shift_input = QLineEdit()
        self.shift_input.setPlaceholderText("e.g. 1.55")
        
        # Tolerance Input
        self.tolerance_input = QLineEdit()
        self.tolerance_input.setText("0.05")
        self.tolerance_input.setFixedWidth(55)
        
        # Search Button
        self.search_btn = QPushButton("Search")
        self.search_btn.clicked.connect(self.search_db)
        
        # Help Button
        self.help_btn = QPushButton("Help")
        self.help_btn.clicked.connect(self.help)
        
        # About Button
        self.about_btn = QPushButton("About")
        self.about_btn.clicked.connect(self.about)
        
        # Add widgets to control panel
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
        
        layout.addLayout(control_layout)
        layout.addWidget(self.table)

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
            SELECT impurity, atom_group, multiplicity, shift 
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
            self.table.setItem(row_idx, 0, QTableWidgetItem(str(row_data[0])))
            
            # Formatted Atom Group (ignoring numbers inside parentheses)
            raw_group = str(row_data[1]) if row_data[1] else ""
            formatted_group = self.format_atom_group(raw_group)
            self.table.setItem(row_idx, 1, QTableWidgetItem(formatted_group))
            
            self.table.setItem(row_idx, 2, QTableWidgetItem(str(row_data[2]) if row_data[2] else "-"))
            self.table.setItem(row_idx, 3, QTableWidgetItem(str(row_data[3])))
    
    def help(self):
        help_text = (
            "NMR Chemical Shift Impurity Finder Help:\n\n"
            "1. Select the nucleus (¹H or ¹³C) from the dropdown.\n"
            "2. Choose the solvent from the list.\n"
            "3. Enter the target chemical shift in ppm (e.g., 1.55).\n"
            "4. Specify the tolerance (default is ±0.05 ppm).\n"
            "5. Click 'Search' to find matching impurities.\n\n"
            "The results will display the impurity name, atom group, multiplicity, and shift."
        )
        QMessageBox.information(self, "Help", help_text)

    def about(self):
        about_text = (
            "NMR Chemical Shift Impurity Finder\n"
            "Version 1.0\n"
            "Developed by bsarmez@ttk\n\n"
            "data source:\n"
            "Gregory R. Fulmer, Alexander J. M. Miller, Nathaniel H. Sherden, Hugo E. Gottlieb, Abraham Nudelman, Brian M. Stoltz, John E. Bercaw, Karen I. Goldberg;\n" 
            "NMR Chemical Shifts of Trace Impurities: Common Laboratory Solvents, Organics, and Gases in Deuterated Solvents Relevant to the Organometallic Chemist.\n"
            "Organometallics 10 May 2010; 29 (9): 2176–2179.\n"
            "https://doi.org/10.1021/om100106e"
        )
        QMessageBox.information(self, "About", about_text)
    
    def format_atom_group(self, text):
        """Converts numbers to subscript *except* when they are inside parentheses."""
        if not text:
            return ""
        
        # Regular expression to match either:
        # 1. Text inside parentheses: \([^)]+\)
        # 2. Any other character/number
        parts = re.split(r'(\([^)]+\))', text)
        formatted_parts = []
        
        for part in parts:
            if part.startswith('(') and part.endswith(')'):
                # Leave parenthesized text untouched (e.g. (4), (2,6))
                formatted_parts.append(part)
            else:
                # Convert numbers to subscript outside parentheses (e.g. CH3 -> CH₃)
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