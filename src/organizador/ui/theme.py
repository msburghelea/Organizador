"""Dark theme inspired by GitHub's interface."""

from __future__ import annotations

from importlib import resources
from pathlib import Path

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

COLORS = {
    "bg": "#0d1117",
    "panel": "#161b22",
    "panel_alt": "#1c2128",
    "border": "#30363d",
    "text": "#e6edf3",
    "muted": "#8b949e",
    "green": "#3fb950",
    "green_btn": "#238636",
    "green_btn_hover": "#2ea043",
    "red": "#f85149",
    "blue": "#2f81f7",
    "blue_btn": "#1f6feb",
    "amber": "#d29922",
    "selection": "#1f2d3d",
}

MONO_FONT = "Cascadia Mono, Consolas, monospace"

QSS = f"""
QWidget {{
    background: {COLORS["bg"]};
    color: {COLORS["text"]};
    font-size: 10pt;
}}
QFrame#Sidebar {{
    background: {COLORS["panel"]};
    border-right: 1px solid {COLORS["border"]};
}}
QFrame#Sidebar QLabel, QDialog QLabel {{ background: transparent; }}
QScrollArea#SidebarScroll, QWidget#SidebarContent {{ background: transparent; border: none; }}
QComboBox {{
    background: {COLORS["bg"]}; border: 1px solid {COLORS["border"]};
    border-radius: 6px; padding: 6px 8px;
}}
QComboBox:focus {{ border-color: {COLORS["blue"]}; }}
QComboBox QAbstractItemView {{
    background: {COLORS["panel_alt"]}; border: 1px solid {COLORS["border"]};
    selection-background-color: {COLORS["blue_btn"]};
}}
QLabel#Title {{ font-size: 16pt; font-weight: 600; background: transparent; }}
QLabel#Heading {{ font-size: 13pt; font-weight: 600; background: transparent; }}
QLabel#Section {{
    color: {COLORS["muted"]}; font-size: 9pt; font-weight: 600;
    text-transform: uppercase; background: transparent; margin-top: 10px;
}}
QLabel#Muted {{ color: {COLORS["muted"]}; background: transparent; }}
QLabel#Path {{
    color: {COLORS["muted"]}; font-family: {MONO_FONT}; font-size: 9pt;
    background: {COLORS["bg"]}; border: 1px solid {COLORS["border"]};
    border-radius: 6px; padding: 6px 8px;
}}
QLabel#Badge {{
    color: {COLORS["green"]}; font-family: {MONO_FONT}; font-weight: 600; background: transparent;
}}
QLabel#Notice {{
    color: {COLORS["text"]}; background: #2a2111; border: 1px solid #5c4813;
    border-radius: 6px; padding: 8px 12px;
}}
QLabel#BigIcon {{ font-size: 40pt; background: transparent; }}

QPushButton {{
    background: {COLORS["panel_alt"]};
    border: 1px solid {COLORS["border"]};
    border-radius: 6px;
    padding: 6px 14px;
}}
QPushButton:hover {{ background: #262c36; border-color: #8b949e; }}
QPushButton:pressed {{ background: #31363f; }}
QPushButton:disabled {{ color: #484f58; background: {COLORS["panel"]}; border-color: #21262d; }}
QPushButton:checked {{ border-color: {COLORS["blue"]}; background: {COLORS["selection"]}; }}
QPushButton#Primary {{ background: {COLORS["blue_btn"]}; border-color: {COLORS["blue_btn"]}; font-weight: 600; }}
QPushButton#Primary:hover {{ background: {COLORS["blue"]}; }}
QPushButton#Merge {{ background: {COLORS["green_btn"]}; border-color: #2ea04366; font-weight: 600; padding: 7px 18px; }}
QPushButton#Merge:hover {{ background: {COLORS["green_btn_hover"]}; }}
QPushButton#Merge:disabled {{ background: #1b3a26; color: #6e7681; border-color: #21262d; }}
QPushButton#Primary:disabled {{ background: #172a45; color: #6e7681; border-color: #21262d; }}
QPushButton#Danger {{ color: {COLORS["red"]}; }}
QPushButton#Danger:hover {{ background: #da3633; color: white; border-color: #da3633; }}

QFrame#Composer {{
    background: {COLORS["panel"]};
    border: 1px solid {COLORS["border"]};
    border-radius: 10px;
}}
QFrame#Composer QLabel {{ background: transparent; }}
QPlainTextEdit#ComposerText {{ background: {COLORS["bg"]}; font-size: 10.5pt; }}
QPushButton#LinkButton {{ background: transparent; border: none; padding: 4px 6px; }}
QPushButton#LinkButton:hover {{ text-decoration: underline; background: transparent; }}
QPushButton#Crumb {{
    background: transparent; border: none; border-radius: 4px; padding: 1px 4px;
    color: {COLORS["muted"]}; font-family: {MONO_FONT}; font-size: 9pt;
}}
QPushButton#Crumb:hover {{ background: {COLORS["panel_alt"]}; color: {COLORS["text"]}; }}
QPushButton#Crumb:disabled {{ background: transparent; color: {COLORS["text"]}; }}
QPushButton#UpButton {{ font-size: 13pt; padding: 0; }}
QLabel#Summary {{ background: transparent; color: {COLORS["text"]}; }}
QFrame#Card {{
    background: {COLORS["bg"]};
    border: 1px solid {COLORS["border"]};
    border-radius: 8px;
}}
QFrame#CardHeader {{
    background: {COLORS["panel"]};
    border: none;
    border-bottom: 1px solid {COLORS["border"]};
    border-top-left-radius: 8px; border-top-right-radius: 8px;
}}
QFrame#CardHeader QLabel {{ background: transparent; }}

QTreeWidget, QListWidget {{
    background: {COLORS["bg"]};
    border: none;
    outline: 0;
    alternate-background-color: {COLORS["bg"]};
}}
QTreeWidget::item, QListWidget::item {{ padding: 4px 2px; border: none; }}
QTreeWidget::item:selected, QListWidget::item:selected {{ background: {COLORS["selection"]}; color: {COLORS["text"]}; }}
QTreeWidget::item:hover {{ background: #161b22; }}
QHeaderView::section {{
    background: {COLORS["panel"]}; color: {COLORS["muted"]};
    border: none; border-bottom: 1px solid {COLORS["border"]};
    padding: 6px 8px; font-weight: 600;
}}
QCheckBox, QRadioButton {{ background: transparent; spacing: 8px; }}
QCheckBox::indicator, QTreeWidget::indicator, QRadioButton::indicator {{ width: 15px; height: 15px; }}
QLineEdit, QTextEdit, QPlainTextEdit {{
    background: {COLORS["bg"]}; border: 1px solid {COLORS["border"]};
    border-radius: 6px; padding: 6px 8px; selection-background-color: {COLORS["blue_btn"]};
}}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {{ border-color: {COLORS["blue"]}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: #30363d; border-radius: 5px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #484f58; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar:horizontal {{ height: 0; }}
QMenu {{
    background: {COLORS["panel_alt"]}; border: 1px solid {COLORS["border"]};
    border-radius: 8px; padding: 4px;
}}
QMenu::item {{ padding: 6px 24px 6px 12px; border-radius: 4px; background: transparent; }}
QMenu::item:selected {{ background: {COLORS["blue_btn"]}; color: white; }}
QMenu::separator {{ height: 1px; background: {COLORS["border"]}; margin: 4px 6px; }}
QToolTip {{ background: {COLORS["panel_alt"]}; color: {COLORS["text"]}; border: 1px solid {COLORS["border"]}; padding: 4px; }}
QMessageBox, QDialog {{ background: {COLORS["panel"]}; }}
QStatusBar {{ background: {COLORS["panel"]}; color: {COLORS["muted"]}; border-top: 1px solid {COLORS["border"]}; }}
"""


def _indicator_qss() -> str:
    """Checkbox and radio images (Fusion's defaults are almost invisible on dark)."""
    data = resources.files("organizador.data")

    def url(name: str) -> str:
        return f"url({Path(str(data / name)).as_posix()})"

    return f"""
QCheckBox::indicator:unchecked, QTreeWidget::indicator:unchecked {{ image: {url("check_off.svg")}; }}
QCheckBox::indicator:checked, QTreeWidget::indicator:checked {{ image: {url("check_on.svg")}; }}
QCheckBox::indicator:indeterminate, QTreeWidget::indicator:indeterminate {{ image: {url("check_partial.svg")}; }}
QRadioButton::indicator:unchecked {{ image: {url("radio_off.svg")}; }}
QRadioButton::indicator:checked {{ image: {url("radio_on.svg")}; }}
QRadioButton::indicator:disabled {{ image: {url("radio_disabled.svg")}; }}
"""


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(COLORS["bg"]))
    palette.setColor(QPalette.WindowText, QColor(COLORS["text"]))
    palette.setColor(QPalette.Base, QColor(COLORS["bg"]))
    palette.setColor(QPalette.AlternateBase, QColor(COLORS["panel"]))
    palette.setColor(QPalette.Text, QColor(COLORS["text"]))
    palette.setColor(QPalette.Button, QColor(COLORS["panel_alt"]))
    palette.setColor(QPalette.ButtonText, QColor(COLORS["text"]))
    palette.setColor(QPalette.Highlight, QColor(COLORS["blue_btn"]))
    palette.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    palette.setColor(QPalette.ToolTipBase, QColor(COLORS["panel_alt"]))
    palette.setColor(QPalette.ToolTipText, QColor(COLORS["text"]))
    palette.setColor(QPalette.Link, QColor(COLORS["blue"]))
    palette.setColor(QPalette.LinkVisited, QColor(COLORS["blue"]))
    app.setPalette(palette)
    font = QFont("Segoe UI")
    font.setPointSize(10)
    app.setFont(font)
    app.setStyleSheet(QSS + _indicator_qss())
