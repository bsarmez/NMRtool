from __future__ import annotations

import ctypes
import re
import sys
from typing import Any

from PyQt6.QtCore import QObject, QSettings, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QGuiApplication, QImage, QPalette, QPixmap
from PyQt6.QtWidgets import QApplication, QWidget

try:
    import numpy as np
except ImportError:
    np = None  # type: ignore[assignment]


# ---------------------------------------------------------------------------
# Design Tokens — 1:1 mirror of styles_3.css (:root and [data-theme="dark"])
# Embedded here so PyInstaller builds do not need an external styles.css file.
# ---------------------------------------------------------------------------
LIGHT_PALETTE: dict[str, str] = {
    # Surfaces & Borders
    "bg": "#f6f8fa",
    "surface": "#ffffff",
    "surface-subtle": "#f9fbfd",
    "surface-muted": "#f4f6f9",
    "surface-alt": "#fcfdff",
    "surface-hover": "#f3f4f6",
    "surface-pill": "#f0f4f8",
    "surface-chip": "#f8fafc",
    "surface-box": "#fafafa",
    "input-bg": "#ffffff",
    "border": "#d0d7de",
    "border-subtle": "#eaeef2",
    "border-canvas": "#e1e4e8",
    # Text
    "text": "#1f2328",
    "muted": "#57606a",
    "muted-light": "#8c959f",
    "badge-muted-text": "#57606a",
    # Header & Tabs
    "header-bg": "#1f4e78",
    "header-text": "#ffffff",
    "header-border": "transparent",
    "header-btn-bg": "rgba(255, 255, 255, 0.16)",
    "header-btn-border": "rgba(255, 255, 255, 0.30)",
    "header-btn-hover": "rgba(255, 255, 255, 0.25)",
    "tab-hover-bg": "rgba(255, 255, 255, 0.60)",
    # Brand, Buttons & Semantic
    "primary": "#1f4e78",
    "primary-hover": "#163a5a",
    "btn-primary-bg": "#1f4e78",
    "btn-primary-hover": "#163a5a",
    "on-primary": "#ffffff",
    "focus-ring": "rgba(31, 78, 120, 0.35)",
    "accent": "#cf222e",
    "accent-bg": "#ffebe9",
    "callout-bg": "#eef6fc",
    # Match / Completeness Badges
    "success-bg": "#dafbe1",
    "success-border": "#aceebb",
    "success-text": "#116329",
    "info-bg": "#ddf4ff",
    "info-text": "#0969da",
    # 2D Structure Image Presentation
    "struct-img-bg": "#ffffff",
    "struct-img-filter": "none",
    "struct-img-blend": "normal",
    # Interactive NMR Spectrum Canvas Palette
    "canvas-bg": "#ffffff",
    "canvas-plot-bg": "#fcfdff",
    "canvas-grid": "#e6ebf1",
    "canvas-axis": "#8c959f",
    "canvas-tick": "#57606a",
    "canvas-axis-title": "#1f2328",
    "canvas-solvent": "#8c959f",
    "canvas-trace": "#1f4e78",
    "canvas-trace-fill": "rgba(31, 78, 120, 0.14)",
    "canvas-label-bg": "#eef6fc",
    "canvas-label-border": "#1f4e78",
    "canvas-label-text": "#0a3069",
    "canvas-match": "#cf222e",
    "canvas-match-fill": "rgba(207, 34, 46, 0.24)",
    "canvas-match-label-bg": "#ffebe9",
    "canvas-match-label-border": "#cf222e",
    "canvas-match-label-text": "#a40e26",
    "canvas-zoom-fill": "rgba(9, 105, 218, 0.18)",
    "canvas-zoom-border": "#0969da",
}

DARK_PALETTE: dict[str, str] = {
    # Surfaces & Borders
    "bg": "#0d1117",
    "surface": "#161b22",
    "surface-subtle": "#1c2128",
    "surface-muted": "#1c2128",
    "surface-alt": "#131820",
    "surface-hover": "#262c36",
    "surface-pill": "#21262d",
    "surface-chip": "#1c2128",
    "surface-box": "#1c2128",
    "input-bg": "#0d1117",
    "border": "#30363d",
    "border-subtle": "#21262d",
    "border-canvas": "#30363d",
    # Text
    "text": "#e6edf3",
    "muted": "#9198a1",
    "muted-light": "#6e7681",
    "badge-muted-text": "#b1bac4",
    # Header & Tabs
    "header-bg": "#162638",
    "header-text": "#e6edf3",
    "header-border": "#2a3f57",
    "header-btn-bg": "rgba(255, 255, 255, 0.08)",
    "header-btn-border": "rgba(255, 255, 255, 0.18)",
    "header-btn-hover": "rgba(255, 255, 255, 0.16)",
    "tab-hover-bg": "rgba(177, 186, 196, 0.10)",
    # Brand, Buttons & Semantic
    "primary": "#58a6ff",
    "primary-hover": "#79b8ff",
    "btn-primary-bg": "#2563a1",
    "btn-primary-hover": "#2f74ba",
    "on-primary": "#ffffff",
    "focus-ring": "rgba(88, 166, 255, 0.45)",
    "accent": "#f85149",
    "accent-bg": "rgba(248, 81, 73, 0.16)",
    "callout-bg": "rgba(56, 139, 253, 0.14)",
    # Match / Completeness Badges
    "success-bg": "rgba(46, 160, 67, 0.18)",
    "success-border": "rgba(63, 185, 80, 0.42)",
    "success-text": "#56d364",
    "info-bg": "rgba(56, 139, 253, 0.18)",
    "info-text": "#79c0ff",
    # 2D Structure Image Presentation
    "struct-img-bg": "transparent",
    "struct-img-filter": "invert(1) hue-rotate(180deg)",
    "struct-img-blend": "lighten",
    # Interactive NMR Spectrum Canvas Palette
    "canvas-bg": "#10151c",
    "canvas-plot-bg": "#0d1117",
    "canvas-grid": "#21262d",
    "canvas-axis": "#6e7681",
    "canvas-tick": "#9198a1",
    "canvas-axis-title": "#e6edf3",
    "canvas-solvent": "#8b949e",
    "canvas-trace": "#58a6ff",
    "canvas-trace-fill": "rgba(88, 166, 255, 0.18)",
    "canvas-label-bg": "#162a42",
    "canvas-label-border": "#58a6ff",
    "canvas-label-text": "#cae1ff",
    "canvas-match": "#ff7b72",
    "canvas-match-fill": "rgba(255, 123, 114, 0.25)",
    "canvas-match-label-bg": "#3b181b",
    "canvas-match-label-border": "#ff7b72",
    "canvas-match-label-text": "#ffdcd7",
    "canvas-zoom-fill": "rgba(88, 166, 255, 0.20)",
    "canvas-zoom-border": "#58a6ff",
}

THEMES: dict[str, dict[str, str]] = {
    "light": LIGHT_PALETTE,
    "dark": DARK_PALETTE,
}

_RGBA_RE = re.compile(
    r"rgba\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*([0-9]*\.?[0-9]+)\s*\)",
    re.IGNORECASE,
)

# W3C Filter Effects Level 1 matrix for hue-rotate(180deg)
_HUE_ROTATE_180 = (
    (-0.574, 1.430, 0.144),
    (0.426, 0.430, 0.144),
    (0.426, 1.430, -0.856),
)

_ACTIVE_MANAGER: ThemeManager | None = None


# ---------------------------------------------------------------------------
# Color Conversion Helpers (CSS token -> Qt QSS / QColor / Matplotlib)
# ---------------------------------------------------------------------------
def to_qss_color(value: str) -> str:
    """Convert CSS rgba(r, g, b, 0..1) into Qt QSS rgba(r, g, b, 0..255)."""
    match = _RGBA_RE.fullmatch(value.strip())
    if not match:
        return value
    r, g, b, a_raw = match.groups()
    a_val = float(a_raw)
    a_int = int(round(a_val * 255)) if a_val <= 1.0 else int(round(min(a_val, 255)))
    return f"rgba({r}, {g}, {b}, {a_int})"


def to_qcolor(value: str) -> QColor:
    """Parse a CSS hex or rgba(...) string into a QColor."""
    stripped = value.strip()
    if stripped.lower() == "transparent":
        return QColor(0, 0, 0, 0)
    match = _RGBA_RE.fullmatch(stripped)
    if match:
        r, g, b, a_raw = match.groups()
        a_val = float(a_raw)
        a_int = int(round(a_val * 255)) if a_val <= 1.0 else int(round(min(a_val, 255)))
        return QColor(int(r), int(g), int(b), a_int)
    return QColor(stripped)


def to_mpl_color(value: str) -> str | tuple[float, float, float, float]:
    """Convert a CSS hex or rgba(...) token into a Matplotlib-compatible color."""
    stripped = value.strip()
    match = _RGBA_RE.fullmatch(stripped)
    if not match:
        return stripped
    r, g, b, a_raw = match.groups()
    a_val = float(a_raw)
    if a_val > 1.0:
        a_val /= 255.0
    return (int(r) / 255.0, int(g) / 255.0, int(b) / 255.0, max(0.0, min(1.0, a_val)))


# ---------------------------------------------------------------------------
# Structure Image Dark-Mode Adaptation (matches styles_3.css filter & blend)
# ---------------------------------------------------------------------------
def prepare_structure_pixmap(
    pixmap: QPixmap,
    palette: dict[str, str],
    is_dark: bool,
) -> QPixmap:
    """Apply CSS-equivalent invert(1) + hue-rotate(180deg) + lighten blend in dark mode.

    If styles tokens override `struct-img-filter` to "none" (e.g., to keep a soft light
    card behind 2D structures), the original pixmap is returned unchanged.
    """
    if (
        not is_dark
        or pixmap.isNull()
        or palette.get("struct-img-filter", "none").strip().lower() == "none"
        or np is None
    ):
        return pixmap

    try:
        img = pixmap.toImage().convertToFormat(QImage.Format.Format_RGBA8888)
        w, h = img.width(), img.height()
        bpl = img.bytesPerLine()
        ptr = img.bits()
        ptr.setsize(img.sizeInBytes())

        # Slice away any per-row alignment padding before reshaping
        raw = np.frombuffer(ptr, dtype=np.uint8).reshape((h, bpl))[:, : w * 4]
        rgba = raw.reshape((h, w, 4)).copy()

        rgb = rgba[:, :, :3].astype(np.float32)
        alpha = rgba[:, :, 3]

        # 1) CSS invert(1)
        inv = 255.0 - rgb

        # 2) CSS hue-rotate(180deg)
        m = np.array(_HUE_ROTATE_180, dtype=np.float32)
        rotated = np.clip(inv @ m.T, 0.0, 255.0)

        # 3) CSS mix-blend-mode: lighten against the structure card background
        if palette.get("struct-img-blend", "normal").strip().lower() == "lighten":
            bg_c = to_qcolor(palette.get("surface-box", "#1c2128"))
            bg_rgb = np.array([bg_c.red(), bg_c.green(), bg_c.blue()], dtype=np.float32)
            rotated = np.maximum(rotated, bg_rgb)

        out = np.empty_like(rgba)
        out[:, :, :3] = np.where(alpha[:, :, None] > 0, np.round(rotated), 0).astype(np.uint8)
        out[:, :, 3] = alpha

        out_contig = np.ascontiguousarray(out)
        result_img = QImage(out_contig.data, w, h, w * 4, QImage.Format.Format_RGBA8888).copy()
        return QPixmap.fromImage(result_img)
    except Exception:
        return pixmap


# ---------------------------------------------------------------------------
# OS Detection & Native Windows Titlebar Sync
# ---------------------------------------------------------------------------
def detect_system_theme() -> str:
    """Return 'dark' if the OS prefers dark mode, otherwise 'light'."""
    try:
        hints = QGuiApplication.styleHints()
        color_scheme = getattr(Qt, "ColorScheme", None)
        if hints is not None and color_scheme is not None and hasattr(hints, "colorScheme"):
            if hints.colorScheme() == color_scheme.Dark:
                return "dark"
    except Exception:
        pass
    return "light"


def apply_windows_titlebar_theme(widget: QWidget, is_dark: bool) -> None:
    """Best-effort immersive dark titlebar on Windows 10/11 (no-op elsewhere)."""
    if sys.platform != "win32":
        return
    try:
        hwnd = ctypes.c_void_p(int(widget.winId()))
        value = ctypes.c_int(1 if is_dark else 0)
        dwmapi = ctypes.windll.dwmapi
        # 20 = DWMWA_USE_IMMERSIVE_DARK_MODE (Win11 / Win10 20H1+), 19 = older Win10
        res = dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
        if res != 0:
            dwmapi.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass


# ---------------------------------------------------------------------------
# QPalette & QSS Builders
# ---------------------------------------------------------------------------
def build_qpalette(p: dict[str, str]) -> QPalette:
    """Build a Qt palette aligned with the CSS tokens (including rich-text link colors)."""
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, to_qcolor(p["bg"]))
    pal.setColor(QPalette.ColorRole.WindowText, to_qcolor(p["text"]))
    pal.setColor(QPalette.ColorRole.Base, to_qcolor(p["input-bg"]))
    pal.setColor(QPalette.ColorRole.AlternateBase, to_qcolor(p["surface-subtle"]))
    pal.setColor(QPalette.ColorRole.ToolTipBase, to_qcolor(p["surface"]))
    pal.setColor(QPalette.ColorRole.ToolTipText, to_qcolor(p["text"]))
    pal.setColor(QPalette.ColorRole.Text, to_qcolor(p["text"]))
    pal.setColor(QPalette.ColorRole.PlaceholderText, to_qcolor(p["muted-light"]))
    pal.setColor(QPalette.ColorRole.Button, to_qcolor(p["surface"]))
    pal.setColor(QPalette.ColorRole.ButtonText, to_qcolor(p["text"]))
    pal.setColor(QPalette.ColorRole.BrightText, to_qcolor(p["accent"]))
    pal.setColor(QPalette.ColorRole.Link, to_qcolor(p["primary"]))
    pal.setColor(QPalette.ColorRole.LinkVisited, to_qcolor(p["primary-hover"]))
    pal.setColor(QPalette.ColorRole.Highlight, to_qcolor(p["primary"]))
    pal.setColor(QPalette.ColorRole.HighlightedText, to_qcolor(p["on-primary"]))

    # Keep disabled controls clearly muted
    muted = to_qcolor(p["muted-light"])
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, muted)
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, muted)
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, muted)
    return pal


def build_stylesheet(p: dict[str, str]) -> str:
    """Generate application-wide QSS mapped to the exact styles_3.css tokens."""
    c_callout = to_qss_color(p["callout-bg"])
    c_tab_hover = to_qss_color(p["tab-hover-bg"])
    c_struct_img_bg = to_qss_color(p["struct-img-bg"])
    c_struct_img_border = (
        p["border-subtle"]
        if p.get("struct-img-bg", "").strip().lower() == "transparent"
        else p["border-canvas"]
    )

    return f"""
        QMainWindow, QDialog, QWidget {{
            background-color: {p['bg']};
            color: {p['text']};
        }}
        QLabel {{
            background-color: transparent;
            color: {p['text']};
        }}
        QGroupBox {{
            background-color: {p['surface']};
            border: 1px solid {p['border']};
            border-radius: 8px;
            margin-top: 10px;
            padding: 10px 8px 8px 8px;
        }}
        QGroupBox::title {{
            subcontrol-origin: margin;
            left: 10px;
            padding: 0 4px;
            color: {p['muted']};
        }}
        /* Tabs */
        QTabWidget::pane {{
            background-color: {p['surface']};
            border: 1px solid {p['border']};
            border-radius: 8px;
            top: -1px;
        }}
        QTabBar::tab {{
            background-color: transparent;
            color: {p['muted']};
            border: 1px solid transparent;
            border-bottom: none;
            border-top-left-radius: 8px;
            border-top-right-radius: 8px;
            padding: 7px 14px;
            margin-right: 2px;
            font-weight: 600;
        }}
        QTabBar::tab:hover:!selected {{
            background-color: {c_tab_hover};
            color: {p['text']};
        }}
        QTabBar::tab:selected {{
            background-color: {p['surface']};
            color: {p['primary']};
            border-color: {p['border']};
            border-bottom-color: {p['surface']};
        }}
        /* Buttons */
        QPushButton {{
            background-color: {p['surface']};
            color: {p['text']};
            border: 1px solid {p['border']};
            border-radius: 6px;
            padding: 5px 12px;
            min-height: 20px;
        }}
        QPushButton:hover {{
            background-color: {p['surface-hover']};
            border-color: {p['muted-light']};
        }}
        QPushButton:pressed {{
            background-color: {p['surface-pill']};
        }}
        QPushButton:disabled {{
            color: {p['muted-light']};
            border-color: {p['border-subtle']};
            background-color: {p['surface-subtle']};
        }}
        QPushButton#primaryBtn {{
            background-color: {p['btn-primary-bg']};
            color: {p['on-primary']};
            border: 1px solid {p['btn-primary-bg']};
            font-weight: 600;
        }}
        QPushButton#primaryBtn:hover {{
            background-color: {p['btn-primary-hover']};
            border-color: {p['btn-primary-hover']};
        }}
        QPushButton#themeToggleBtn {{
            background-color: {p['surface']};
            color: {p['text']};
            border: 1px solid {p['border']};
            font-weight: 500;
        }}
        QPushButton#themeToggleBtn:hover {{
            background-color: {p['surface-hover']};
            border-color: {p['primary']};
        }}
        /* Inputs */
        QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
            background-color: {p['input-bg']};
            color: {p['text']};
            border: 1px solid {p['border']};
            border-radius: 6px;
            padding: 4px 8px;
            selection-background-color: {p['primary']};
            selection-color: {p['on-primary']};
        }}
        QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus,
        QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
            border-color: {p['primary']};
        }}
        QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled {{
            background-color: {p['surface-subtle']};
            color: {p['muted-light']};
            border-color: {p['border-subtle']};
        }}
        QComboBox QAbstractItemView {{
            background-color: {p['surface']};
            color: {p['text']};
            border: 1px solid {p['border']};
            selection-background-color: {c_callout};
            selection-color: {p['text']};
            outline: 0;
        }}
        QCheckBox {{
            color: {p['text']};
            spacing: 6px;
            background-color: transparent;
        }}
        QCheckBox:disabled {{
            color: {p['muted-light']};
        }}
        /* Tables & Headers */
        QTableView, QTableWidget, QListWidget, QTreeWidget {{
            background-color: {p['surface']};
            alternate-background-color: {p['surface-subtle']};
            color: {p['text']};
            gridline-color: {p['border-subtle']};
            border: 1px solid {p['border']};
            border-radius: 8px;
            selection-background-color: {c_callout};
            selection-color: {p['text']};
        }}
        QHeaderView::section {{
            background-color: {p['bg']};
            color: {p['muted']};
            border: none;
            border-right: 1px solid {p['border-subtle']};
            border-bottom: 1px solid {p['border']};
            padding: 6px 8px;
            font-weight: 600;
        }}
        QTableCornerButton::section {{
            background-color: {p['bg']};
            border: none;
            border-bottom: 1px solid {p['border']};
        }}
        /* Dialogs & Popups */
        QMessageBox {{
            background-color: {p['surface']};
            color: {p['text']};
        }}
        QMessageBox QLabel {{
            color: {p['text']};
            background-color: transparent;
        }}
        QMenuBar, QMenu, QStatusBar, QToolBar {{
            background-color: {p['surface']};
            color: {p['text']};
            border: none;
        }}
        QMenu::item:selected {{
            background-color: {c_callout};
            color: {p['text']};
        }}
        QToolTip {{
            background-color: {p['surface-subtle']};
            color: {p['text']};
            border: 1px solid {p['border']};
            padding: 4px 6px;
        }}
        /* Scrollbars */
        QScrollBar:vertical, QScrollBar:horizontal {{
            background-color: {p['bg']};
            border: none;
        }}
        QScrollBar:vertical {{
            width: 10px;
        }}
        QScrollBar:horizontal {{
            height: 10px;
        }}
        QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{
            background-color: {p['border']};
            border-radius: 4px;
            min-height: 24px;
            min-width: 24px;
        }}
        QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover {{
            background-color: {p['muted-light']};
        }}
        QScrollBar::add-line, QScrollBar::sub-line {{
            width: 0px;
            height: 0px;
        }}
        /* NMRSpectrumDialog Named Widgets */
        QFrame#structCard {{
            background-color: {p['surface-box']};
            border: 1px solid {p['border']};
            border-radius: 6px;
        }}
        QFrame#structCard QLabel {{
            border: none;
            background-color: transparent;
        }}
        QLabel#structHeader {{
            color: {p['text']};
            font-size: 12px;
        }}
        QLabel#structMeta {{
            color: {p['muted']};
            font-size: 11px;
        }}
        QLabel#structImage {{
            background-color: {c_struct_img_bg};
            border: 1px solid {c_struct_img_border};
            border-radius: 4px;
        }}
        QFrame#statusStrip {{
            background-color: {p['surface-muted']};
            border: 1px solid {p['border']};
            border-radius: 4px;
        }}
        QFrame#statusStrip QLabel {{
            border: none;
            background-color: transparent;
        }}
        QLabel#cursorReadout {{
            font-family: Consolas, monospace;
            font-size: 11px;
            color: {p['text']};
        }}
        QLabel#gestureHint {{
            font-size: 11px;
            color: {p['muted']};
        }}
        QLabel#citationStrip {{
            color: {p['muted']};
            font-size: 11px;
            background-color: transparent;
        }}
    """


# ---------------------------------------------------------------------------
# ThemeManager (OS fallback + QSettings persistence + live signal)
# ---------------------------------------------------------------------------
class ThemeManager(QObject):
    theme_changed = pyqtSignal(str, dict)

    def __init__(self, org: str = "bsarmez@ttk", app_name: str = "NMRTool") -> None:
        super().__init__()
        self._settings = QSettings(org, app_name)
        saved = self._settings.value("ui/theme")
        self._mode: str = saved if saved in THEMES else detect_system_theme()

        # Mirror nmr_template_4.html: follow OS scheme live if no user choice was saved
        try:
            hints = QGuiApplication.styleHints()
            if hints is not None and hasattr(hints, "colorSchemeChanged"):
                hints.colorSchemeChanged.connect(self._on_system_scheme_changed)
        except Exception:
            pass

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def is_dark(self) -> bool:
        return self._mode == "dark"

    @property
    def palette(self) -> dict[str, str]:
        return THEMES[self._mode]

    def _on_system_scheme_changed(self, _scheme: Any) -> None:
        saved = self._settings.value("ui/theme")
        if saved in THEMES:
            return
        detected = detect_system_theme()
        if detected != self._mode:
            self.apply(detected, persist=False)

    def apply(self, mode: str | None = None, persist: bool = True) -> None:
        if mode in THEMES:
            self._mode = mode
            if persist:
                self._settings.setValue("ui/theme", self._mode)
        app = QApplication.instance()
        if app is not None:
            pal = self.palette
            app.setPalette(build_qpalette(pal))
            app.setStyleSheet(build_stylesheet(pal))
        self.theme_changed.emit(self._mode, dict(self.palette))

    def toggle(self) -> str:
        next_mode = "light" if self._mode == "dark" else "dark"
        self.apply(next_mode, persist=True)
        return next_mode


def set_theme_manager(manager: ThemeManager) -> None:
    """Register the app-wide ThemeManager so dialogs can auto-attach without signature changes."""
    global _ACTIVE_MANAGER
    _ACTIVE_MANAGER = manager


def get_theme_manager() -> ThemeManager:
    """Return the active ThemeManager, lazily creating one if needed."""
    global _ACTIVE_MANAGER
    if _ACTIVE_MANAGER is None:
        _ACTIVE_MANAGER = ThemeManager()
    return _ACTIVE_MANAGER