"""Folder overview: what is in the chosen folder, and how the user wants it sorted.

Shown as soon as a folder is picked. The bottom "composer" works like a chat
box: write how you want it organized and send it to Gemini, or sort by type
with the built-in rules.
"""

from __future__ import annotations

import os
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QFileInfo, Qt, QUrl, Signal
from PySide6.QtGui import QBrush, QColor, QDesktopServices, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFileIconProvider,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..core.folders import project_marker
from ..core.scanner import scan
from ..strategies.by_extension import SHORTCUT_EXTENSIONS, ExtensionStrategy
from .format import human_size, plural
from .theme import COLORS

SORT_ROLE = Qt.UserRole + 10
PATH_ROLE = Qt.UserRole + 11
MAX_CRUMBS = 5
COL_NAME, COL_TYPE, COL_SIZE, COL_DATE = range(4)

AI_EXAMPLES = [
    "Separa lo de clase por asignatura y lo demás por tipo",
    "Lo de clase por asignatura, lo de trabajo aparte, el papeleo personal en otra carpeta y los juegos aparte",
    "Juegos por plataforma (Steam, Epic, Riot…) y apps por uso: programación, diseño, comunicación",
    "Agrupa por proyecto o tema, no por tipo de archivo",
    "Fotos y vídeos por año; documentos en Personal y Trabajo",
]


@dataclass
class OverviewEntry:
    """One row of the overview table (computed off the UI thread)."""

    path: Path
    is_dir: bool
    category: str  # "Documentos", "Juegos", "Carpeta"...
    detail: str  # "pdf", "acceso directo", "7 elementos"...
    size: int  # bytes (files) or number of items (folders)
    modified: datetime


@dataclass
class Overview:
    root: Path
    entries: list[OverviewEntry] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)
    project: str | None = None  # project type if the folder itself is a code project

    @property
    def files(self) -> list[OverviewEntry]:
        return [e for e in self.entries if not e.is_dir]

    @property
    def folders(self) -> list[OverviewEntry]:
        return [e for e in self.entries if e.is_dir]


def read_overview(root: Path, rules: ExtensionStrategy, notices: list[str] | None = None) -> Overview:
    """Scan ``root`` and label every item (safe to call off the UI thread)."""
    scanned = scan(root, include_shortcuts=True)
    overview = Overview(root=root, notices=list(notices or []))
    own = project_marker(root, strong_only=True)
    if own:  # the open folder IS a project: ordering it would break it
        overview.project = own
        overview.notices.append(
            f"Esta carpeta es un proyecto de código ({own}). Ordenarla por dentro lo rompería, "
            "así que aquí no se puede ordenar. Sube a la carpeta que la contiene para moverla entera."
        )
    else:  # inside a project: allowed (the user went there on purpose), with a warning
        parent = next((f for f in root.parents if project_marker(f, strong_only=True)), None)
        if parent is not None:
            overview.notices.append(
                f"Esta carpeta está dentro de «{parent.name}», que es un proyecto de código. "
                "Puedes ordenarla, pero si el proyecto usa estos archivos podría dejar de funcionar."
            )
    if scanned.truncated:
        overview.notices.append(
            f"La carpeta tiene muchísimos archivos: solo se muestran los primeros {len(scanned.files)}."
        )
    for item in scanned.files:
        folder, _reason = rules.classify(item)
        detail = "acceso directo" if item.extension in SHORTCUT_EXTENSIONS else (item.extension or "sin extensión")
        overview.entries.append(
            OverviewEntry(item.path, False, folder or "Sin categoría", detail, item.size, item.modified)
        )
    for item in scanned.folders:
        try:
            count = sum(1 for _ in os.scandir(item.path))
        except OSError:
            count = 0
        overview.entries.append(OverviewEntry(item.path, True, "Carpeta", "", count, item.modified))
    return overview


class _SortableItem(QTreeWidgetItem):
    """Sorts by a hidden key (bytes, dates) instead of the displayed text."""

    def __lt__(self, other: QTreeWidgetItem) -> bool:
        column = self.treeWidget().sortColumn() if self.treeWidget() else 0
        mine, theirs = self.data(column, SORT_ROLE), other.data(column, SORT_ROLE)
        if mine is not None and theirs is not None:
            return mine < theirs
        return super().__lt__(other)


class FolderOverview(QWidget):
    auto_requested = Signal()
    ai_requested = Signal(str)
    configure_requested = Signal()
    refresh_requested = Signal()
    open_requested = Signal()
    navigate_requested = Signal(object)  # Path: the user opened a folder

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._icons = QFileIconProvider()
        self._icon_cache: dict[str, QIcon] = {}
        self._recent: list[str] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(10)

        # Header: folder name, path and summary
        header = QHBoxLayout()
        self.up_button = QPushButton("↑")
        self.up_button.setObjectName("UpButton")
        self.up_button.setToolTip("Subir a la carpeta superior (Retroceso)")
        self.up_button.setFixedSize(34, 34)
        self.up_button.clicked.connect(self._go_up)
        header.addWidget(self.up_button, 0, Qt.AlignTop)
        header.addSpacing(6)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        self.title = QLabel()
        self.title.setObjectName("Heading")
        self.breadcrumb = QHBoxLayout()
        self.breadcrumb.setSpacing(0)
        titles.addWidget(self.title)
        titles.addLayout(self.breadcrumb)
        header.addLayout(titles, 1)
        open_button = QPushButton("Abrir en el Explorador")
        open_button.clicked.connect(self.open_requested.emit)
        refresh = QPushButton("Actualizar")
        refresh.setToolTip("Volver a leer la carpeta")
        refresh.clicked.connect(self.refresh_requested.emit)
        header.addWidget(open_button, 0, Qt.AlignTop)
        header.addWidget(refresh, 0, Qt.AlignTop)
        layout.addLayout(header)

        self.summary = QLabel()
        self.summary.setObjectName("Summary")
        self.summary.setWordWrap(True)
        self.summary.setTextFormat(Qt.RichText)
        layout.addWidget(self.summary)

        self.notice = QLabel()
        self.notice.setObjectName("Notice")
        self.notice.setWordWrap(True)
        self.notice.hide()
        layout.addWidget(self.notice)

        # Content table
        card = QFrame()
        card.setObjectName("Card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(1, 1, 1, 1)
        self.table = QTreeWidget()
        self.table.setColumnCount(4)
        self.table.setHeaderLabels(["Nombre", "Tipo", "Tamaño", "Modificado"])
        self.table.setRootIsDecorated(False)
        self.table.setUniformRowHeights(True)
        self.table.setSortingEnabled(True)
        self.table.setSelectionMode(QTreeWidget.NoSelection)
        self.table.setFocusPolicy(Qt.NoFocus)
        head = self.table.header()
        head.setStretchLastSection(False)
        head.setSectionResizeMode(COL_NAME, QHeaderView.Stretch)
        for col in (COL_TYPE, COL_SIZE, COL_DATE):
            head.setSectionResizeMode(col, QHeaderView.ResizeToContents)
        self.table.itemDoubleClicked.connect(self._on_double_click)
        up = QShortcut(QKeySequence(Qt.Key_Backspace), self)
        up.activated.connect(self._go_up_unless_typing)
        card_layout.addWidget(self.table)
        layout.addWidget(card, 1)

        layout.addWidget(self._build_composer())

    # ------------------------------------------------------------- composer
    def _build_composer(self) -> QFrame:
        composer = QFrame()
        composer.setObjectName("Composer")
        box = QVBoxLayout(composer)
        box.setContentsMargins(12, 10, 12, 10)
        box.setSpacing(8)

        self.instructions = QPlainTextEdit()
        self.instructions.setObjectName("ComposerText")
        self.instructions.setPlaceholderText(
            "¿Cómo quieres ordenarla? Ej.: «Separa lo de clase por asignatura y los juegos por plataforma»"
        )
        self.instructions.setFixedHeight(64)
        self.instructions.setTabChangesFocus(True)
        send = QShortcut(QKeySequence("Ctrl+Return"), self.instructions)
        send.setContext(Qt.WidgetShortcut)
        send.activated.connect(self._ask_ai)
        box.addWidget(self.instructions)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.examples_button = QPushButton("Ejemplos ▾")
        self.examples_button.clicked.connect(self._show_examples)
        self.ai_status = QPushButton()
        self.ai_status.setObjectName("LinkButton")
        self.ai_status.setCursor(Qt.PointingHandCursor)
        self.ai_status.setToolTip("Configurar Gemini")
        self.ai_status.clicked.connect(self.configure_requested.emit)
        self.auto_button = QPushButton("Ordenar por tipo")
        self.auto_button.setToolTip("Usa las reglas automáticas: imágenes, documentos, juegos… (no gasta IA)")
        self.auto_button.clicked.connect(self.auto_requested.emit)
        self.ai_button = QPushButton("Ordenar con Gemini")
        self.ai_button.setObjectName("Primary")
        self.ai_button.setToolTip("Envía tus instrucciones a Gemini (Ctrl+Intro)")
        self.ai_button.clicked.connect(self._ask_ai)
        row.addWidget(self.examples_button)
        row.addWidget(self.ai_status)
        row.addStretch()
        row.addWidget(self.auto_button)
        row.addWidget(self.ai_button)
        box.addLayout(row)
        return composer

    def _ask_ai(self) -> None:
        if self.ai_button.isEnabled():
            self.ai_requested.emit(self.instructions.toPlainText().strip())

    def _show_examples(self) -> None:
        menu = QMenu(self)
        recent = [t for t in self._recent if t not in AI_EXAMPLES]
        if recent:
            menu.addSection("Recientes")
            for text in recent:
                label = text[:80] + ("…" if len(text) > 80 else "")
                menu.addAction(label, lambda t=text: self.instructions.setPlainText(t))
            menu.addSection("Ejemplos")
        for text in AI_EXAMPLES:
            menu.addAction(text, lambda t=text: self.instructions.setPlainText(t))
        menu.exec(self.examples_button.mapToGlobal(self.examples_button.rect().bottomLeft()))

    def set_recent(self, recent: list[str]) -> None:
        self._recent = list(recent)
        if recent and not self.instructions.toPlainText().strip():
            self.instructions.setPlainText(recent[0])

    def set_ai_status(self, connected: bool, model: str) -> None:
        if connected:
            self.ai_status.setText(f"● Gemini · {model}")
            self.ai_status.setStyleSheet(f"color: {COLORS['green']};")
        else:
            self.ai_status.setText("● Configurar Gemini")
            self.ai_status.setStyleSheet(f"color: {COLORS['amber']};")

    project_locked = False

    def set_busy(self, busy: bool) -> None:
        self.examples_button.setEnabled(not busy)
        for widget in (self.auto_button, self.ai_button):
            widget.setEnabled(not busy and not self.project_locked)

    # ----------------------------------------------------------- navigation
    def _build_breadcrumb(self, root: Path) -> None:
        while self.breadcrumb.count():
            item = self.breadcrumb.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()  # deleteLater() is not immediate: hide it now
                widget.setParent(None)
                widget.deleteLater()
        chain = [root, *root.parents][::-1]  # drive first
        if len(chain) > MAX_CRUMBS:
            chain = [chain[0], None, *chain[-(MAX_CRUMBS - 1):]]
        for index, folder in enumerate(chain):
            if index:
                sep = QLabel("›")
                sep.setObjectName("Muted")
                sep.setContentsMargins(4, 0, 4, 0)
                self.breadcrumb.addWidget(sep)
            if folder is None:
                dots = QLabel("…")
                dots.setObjectName("Muted")
                self.breadcrumb.addWidget(dots)
                continue
            label = folder.name or str(folder).rstrip("\\/") or str(folder)
            crumb = QPushButton(label)
            crumb.setObjectName("Crumb")
            crumb.setCursor(Qt.PointingHandCursor)
            crumb.setToolTip(str(folder))
            crumb.setEnabled(folder != root)
            crumb.clicked.connect(lambda _=False, f=folder: self.navigate_requested.emit(f))
            self.breadcrumb.addWidget(crumb)
        self.breadcrumb.addStretch()

    def _go_up(self) -> None:
        root = getattr(self, "root", None)
        if root is not None and root.parent != root:
            self.navigate_requested.emit(root.parent)

    def _go_up_unless_typing(self) -> None:
        if not self.instructions.hasFocus():
            self._go_up()

    def _on_double_click(self, item: QTreeWidgetItem, _column: int) -> None:
        data = item.data(COL_NAME, PATH_ROLE)
        if not data:
            return
        path, is_dir = Path(data[0]), data[1]
        if is_dir:
            self.navigate_requested.emit(path)
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    # ----------------------------------------------------------------- data
    def set_loading(self, root: Path) -> None:
        self.root = root
        self.title.setText(root.name or str(root))
        self._build_breadcrumb(root)
        self.up_button.setEnabled(root.parent != root)
        self.summary.setText("Leyendo la carpeta…")
        self.notice.hide()
        self.table.clear()

    def set_overview(self, overview: Overview) -> None:
        self.set_loading(overview.root)
        files, folders = overview.files, overview.folders
        total_size = sum(e.size for e in files)

        if not overview.entries:
            self.summary.setText("La carpeta está vacía: no hay nada que ordenar.")
        else:
            counts = Counter(e.category for e in files)
            chips = " · ".join(
                f"{name}&nbsp;<span style='color:{COLORS['text']}'>{count}</span>"
                for name, count in counts.most_common(6)
            )
            head = f"<b>{plural(len(files), 'archivo')}</b> · <b>{plural(len(folders), 'carpeta')}</b> · {human_size(total_size)}"
            self.summary.setText(f"{head}<br><span style='color:{COLORS['muted']}'>{chips}</span>")

        self.project_locked = bool(overview.project)
        self.set_busy(False)
        if overview.notices:
            self.notice.setText("\n".join(f"ⓘ  {n}" for n in overview.notices))
            self.notice.show()

        self.table.setSortingEnabled(False)
        muted = QBrush(QColor(COLORS["muted"]))
        for entry in overview.entries:
            item = _SortableItem(self.table)
            item.setText(COL_NAME, f"{entry.path.name}/" if entry.is_dir else entry.path.name)
            item.setIcon(COL_NAME, self._icon_for(entry.path, entry.is_dir))
            item.setData(COL_NAME, SORT_ROLE, (not entry.is_dir, entry.path.name.lower()))
            item.setToolTip(COL_NAME, "Doble clic para entrar" if entry.is_dir else "Doble clic para abrir")
            item.setData(COL_NAME, PATH_ROLE, (str(entry.path), entry.is_dir))
            item.setText(COL_TYPE, f"{entry.category} · {entry.detail}" if entry.detail else entry.category)
            item.setData(COL_TYPE, SORT_ROLE, (entry.category.lower(), entry.detail))
            item.setText(COL_SIZE, plural(entry.size, "elemento") if entry.is_dir else human_size(entry.size))
            item.setData(COL_SIZE, SORT_ROLE, (entry.is_dir, entry.size))
            item.setTextAlignment(COL_SIZE, Qt.AlignRight | Qt.AlignVCenter)
            item.setText(COL_DATE, entry.modified.strftime("%d/%m/%Y"))
            item.setData(COL_DATE, SORT_ROLE, entry.modified.timestamp())
            for col in (COL_TYPE, COL_SIZE, COL_DATE):
                item.setForeground(col, muted)
        self.table.setSortingEnabled(True)
        self.table.sortItems(COL_NAME, Qt.AscendingOrder)

    def _icon_for(self, path: Path, is_dir: bool) -> QIcon:
        if is_dir:
            return self._icons.icon(QFileIconProvider.Folder)
        suffix = path.suffix.lower()
        key = str(path) if suffix in {".lnk", ".url", ".exe", ".ico"} else suffix
        if key not in self._icon_cache:
            self._icon_cache[key] = self._icons.icon(QFileInfo(str(path)))
        return self._icon_cache[key]
