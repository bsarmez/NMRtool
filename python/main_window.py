from PyQt6.QtCore import Qt, QModelIndex
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QComboBox, QPushButton, QTableWidget, QTableWidgetItem,
    QMessageBox, QTabWidget
)
from chem_utils import (
    format_atom_group, parse_shift_bounds, to_subscript, to_superscript,
    CITATIONS, resolve_citation
)
from database import NMRDatabase
from property_dialog import PropertyDialog
from features import register_all_features
from theme import ThemeManager, apply_windows_titlebar_theme, get_theme_manager


class NMRApp(QMainWindow):
    """Primary desktop window hosting Single Shift Search and registered feature tabs."""

    def __init__(self, db: NMRDatabase, theme_manager: ThemeManager | None = None):
        super().__init__()
        self.db = db
        self.theme_manager = theme_manager or get_theme_manager()
        self.setWindowTitle("NMR Chemical Shift Impurity Finder")
        self.resize(920, 550)

        self.init_ui()
        # Listen for live theme switches (including OS scheme changes when unpersisted)
        self.theme_manager.theme_changed.connect(self._on_theme_changed)
        self.load_solvents()
        register_all_features(self)

    def init_ui(self) -> None:
        """Build the utility bar, tab container, and primary Single Shift Search tab."""
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        root_layout = QVBoxLayout(main_widget)
        root_layout.setContentsMargins(8, 8, 8, 8)
        root_layout.setSpacing(6)

        # Top utility bar (Theme toggle / Help / About remain accessible across all tabs)
        top_bar = QHBoxLayout()
        top_bar.addStretch()

        self.theme_btn = QPushButton()
        self.theme_btn.setObjectName("themeToggleBtn")
        self.theme_btn.clicked.connect(self.theme_manager.toggle)
        self._sync_theme_button(self.theme_manager.mode)

        self.help_btn = QPushButton("Help")
        self.help_btn.clicked.connect(self.help)

        self.about_btn = QPushButton("About")
        self.about_btn.clicked.connect(self.about)

        top_bar.addWidget(self.theme_btn)
        top_bar.addWidget(self.help_btn)
        top_bar.addWidget(self.about_btn)
        root_layout.addLayout(top_bar)

        # Feature tabs container
        self.tabs = QTabWidget()
        root_layout.addWidget(self.tabs, stretch=1)

        # Primary tab: Single Shift Search
        single_tab = QWidget()
        layout = QVBoxLayout(single_tab)

        control_layout = QHBoxLayout()

        self.nucleus_combo = QComboBox()
        self.nucleus_combo.addItem(to_superscript("1") + "H", "1H")
        self.nucleus_combo.addItem(to_superscript("13") + "C", "13C")
        self.nucleus_combo.currentIndexChanged.connect(self._on_nucleus_changed)

        self.solvent_combo = QComboBox()

        self.shift_input = QLineEdit()
        self.shift_input.setPlaceholderText("e.g. 1.55")
        self.shift_input.returnPressed.connect(self.search_db)

        self.tolerance_input = QLineEdit()
        self.tolerance_input.setText("0.05")
        self.tolerance_input.setFixedWidth(55)
        self.tolerance_input.returnPressed.connect(self.search_db)

        self.search_btn = QPushButton("Search")
        self.search_btn.setObjectName("primaryBtn")
        self.search_btn.clicked.connect(self.search_db)

        control_layout.addWidget(QLabel("Nucleus:"))
        control_layout.addWidget(self.nucleus_combo)
        control_layout.addWidget(QLabel("Solvent:"))
        control_layout.addWidget(self.solvent_combo)
        control_layout.addWidget(QLabel("Target PPM:"))
        control_layout.addWidget(self.shift_input)
        control_layout.addWidget(QLabel("±"))
        control_layout.addWidget(self.tolerance_input)
        control_layout.addWidget(self.search_btn)
        control_layout.addStretch()

        self.table = QTableWidget()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels(
            ["Impurity", "Atom Group", "Multiplicity", "Shift (ppm)", "Source"]
        )
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.doubleClicked.connect(self.open_properties)

        layout.addLayout(control_layout)
        layout.addWidget(self.table)

        hint_label = QLabel(
            "<i>Tip: Press Enter to search, or double-click any row to view its 2D structure, "
            "properties, and simulated NMR spectrum.</i>"
        )
        layout.addWidget(hint_label)

        self.tabs.addTab(single_tab, "Single Shift Search")

    # ------------------------------------------------------------------
    # Theme Lifecycle & Titlebar Sync
    # ------------------------------------------------------------------
    def showEvent(self, event) -> None:
        """Apply native Windows dark/light titlebar styling once the window is shown."""
        super().showEvent(event)
        apply_windows_titlebar_theme(self, self.theme_manager.is_dark)

    def closeEvent(self, event) -> None:
        """Detach the theme signal cleanly on window close."""
        try:
            self.theme_manager.theme_changed.disconnect(self._on_theme_changed)
        except (TypeError, RuntimeError):
            pass
        super().closeEvent(event)

    def _sync_theme_button(self, mode: str) -> None:
        """Update the header toggle button label and tooltip to reflect the target theme."""
        if mode == "dark":
            self.theme_btn.setText("Light Mode")
            self.theme_btn.setToolTip("Switch to light mode")
        else:
            self.theme_btn.setText("Dark Mode")
            self.theme_btn.setToolTip("Switch to dark mode")

    def _on_theme_changed(self, mode: str, _palette: dict[str, str]) -> None:
        """Keep the toggle button and native titlebar synchronized on theme switches."""
        self._sync_theme_button(mode)
        apply_windows_titlebar_theme(self, mode == "dark")

    # ------------------------------------------------------------------
    # Plugin Hook & Database Search Logic
    # ------------------------------------------------------------------
    def add_feature_tab(self, widget: QWidget, title: str) -> int:
        """Public hook used by python/features/*.py plugins to register UI tabs."""
        return self.tabs.addTab(widget, title)

    def _on_nucleus_changed(self) -> None:
        """Swap default tolerance automatically between 1H (±0.05) and 13C (±0.50)."""
        nucleus = self.nucleus_combo.currentData()
        cur_tol = self.tolerance_input.text().strip()
        if nucleus == "13C" and cur_tol == "0.05":
            self.tolerance_input.setText("0.50")
        elif nucleus == "1H" and cur_tol == "0.50":
            self.tolerance_input.setText("0.05")

    def load_solvents(self) -> None:
        """Populate the solvent dropdown with subscript-formatted display labels."""
        try:
            for sol in self.db.get_solvents():
                self.solvent_combo.addItem(to_subscript(sol), sol)
        except Exception as e:
            QMessageBox.critical(self, "Database Error", f"Failed to load solvents: {e}")

    def search_db(self) -> None:
        """Validate target shift and tolerance, query SQLite, and populate results."""
        nucleus = self.nucleus_combo.currentData()
        solvent = self.solvent_combo.currentData() or self.solvent_combo.currentText()

        shift_text = self.shift_input.text().replace(",", ".").strip()
        tol_text = self.tolerance_input.text().replace(",", ".").strip()
        if not shift_text:
            return

        try:
            target_shift = float(shift_text)
            tolerance = float(tol_text)
        except ValueError:
            QMessageBox.warning(
                self,
                "Invalid Input",
                "Please enter valid numeric values for shift and tolerance.",
            )
            return

        results = self.db.search_shifts(nucleus, solvent, target_shift, tolerance)
        self.table.setRowCount(len(results))

        for row_idx, row_data in enumerate(results):
            item_imp = QTableWidgetItem(str(row_data[0]))
            item_imp.setData(Qt.ItemDataRole.UserRole, row_data[4] if len(row_data) > 4 else "")
            self.table.setItem(row_idx, 0, item_imp)

            raw_group = str(row_data[1]) if row_data[1] else ""
            self.table.setItem(row_idx, 1, QTableWidgetItem(format_atom_group(raw_group)))
            self.table.setItem(row_idx, 2, QTableWidgetItem(str(row_data[2]) if row_data[2] else "-"))
            self.table.setItem(row_idx, 3, QTableWidgetItem(str(row_data[3])))

            raw_source = row_data[5] if len(row_data) > 5 else None
            self.table.setItem(row_idx, 4, QTableWidgetItem(resolve_citation(raw_source)["short"]))

    def open_properties(self, row=None, column=None) -> None:
        """Open PropertyDialog for the double-clicked or currently selected impurity row."""
        if isinstance(row, QModelIndex):
            row = row.row()
        elif row is None or isinstance(row, bool):
            row = self.table.currentRow()

        if row is None or row < 0:
            return

        impurity_name = self.table.item(row, 0).text()
        cas_number = self.table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        current_nucleus = self.nucleus_combo.currentData()
        current_solvent = self.solvent_combo.currentData() or self.solvent_combo.currentText()

        shift_item = self.table.item(row, 3)
        matched_shift = None
        if shift_item:
            bounds = parse_shift_bounds(shift_item.text())
            if bounds:
                matched_shift = (bounds[0] + bounds[1]) / 2.0

        dialog = PropertyDialog(
            impurity_name=impurity_name,
            cas_number=cas_number,
            current_solvent=current_solvent,
            current_nucleus=current_nucleus,
            db=self.db,
            searched_shift=matched_shift,
            parent=self,
        )
        dialog.exec()

    # ------------------------------------------------------------------
    # Info Dialogs
    # ------------------------------------------------------------------
    def help(self) -> None:
        """Display usage instructions for single-shift search and deconvolution."""
        help_text = (
            "NMR Chemical Shift Impurity Finder Help:\n\n"
            "Single Shift Search:\n"
            "1. Select the nucleus (¹H or ¹³C) from the dropdown.\n"
            "2. Choose the solvent from the list.\n"
            "3. Enter the target chemical shift in ppm (e.g., 1.55) and press Enter or click Search.\n"
            "4. Specify the tolerance (default is ±0.05 ppm for ¹H, ±0.50 ppm for ¹³C).\n\n"
            "Multi-Peak Deconvolution:\n"
            "1. Switch to the 'Multi-Peak Deconvolution' tab.\n"
            "2. Paste comma-, space-, or newline-separated unassigned peaks (e.g., 7.26, 3.72, 1.85, 1.26, 0.88).\n"
            "3. Click 'Deconvolve Spectrum' to rank candidate impurities by signal completeness (m/M signals matched).\n\n"
            "Double-click any row to view its 2D structure, physical properties, and simulated NMR spectrum."
        )
        QMessageBox.information(self, "Help", help_text)

    def about(self) -> None:
        """Display application metadata and ACS data-source citations."""
        about_text = (
            "NMR Chemical Shift Impurity Finder\n"
            "Version 1.4\n"
            "Developed by bsarmez@ttk\n\n"
            "Based on:\n"
            f"{CITATIONS['fulmer2010']['acs_plain']}\n\n"
            f"{CITATIONS['babij2016']['acs_plain']}"
        )
        QMessageBox.information(self, "About", about_text)