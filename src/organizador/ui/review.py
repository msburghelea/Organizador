"""The review screen: a "Files changed" view, like a GitHub pull request.

Every proposed move has a checkbox, and every destination folder has a
checkbox that toggles all of its items. The user can also change the plan:
right-click to send an item to another folder (or a new one), double-click a
destination folder to rename it. Nothing is moved until "Aceptar cambios".
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QFileInfo, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QIcon
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileIconProvider,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..core.models import Move, Plan
from ..core.planner import add_move, change_folder, rename_folder
from .format import human_size, plural
from .theme import COLORS

MOVE_ROLE = Qt.UserRole  # index of the Move in plan.moves
GROUP_ROLE = Qt.UserRole + 1  # destination folder, relative to the root
UNCHANGED_ROLE = Qt.UserRole + 2  # path of an item the plan leaves alone
COL_NAME, COL_COUNT, COL_REASON, COL_SIZE = range(4)
CHOSEN_BY_USER = "elegido por ti"


class RenameDialog(QDialog):
    def __init__(self, parent: QWidget, current: str) -> None:
        super().__init__(parent)
        self.setWindowTitle("Renombrar carpeta")
        self.setMinimumWidth(380)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"Nuevo nombre para «{current}»:"))
        self.edit = QLineEdit(current)
        self.edit.selectAll()
        layout.addWidget(self.edit)
        self.remember = QCheckBox("Usar siempre este nombre")
        self.remember.setToolTip("La próxima vez se usará este nombre en lugar del original")
        self.remember.setVisible("/" not in current)  # only simple category names
        layout.addWidget(self.remember)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Renombrar")
        buttons.button(QDialogButtonBox.Cancel).setText("Cancelar")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def name(self) -> str:
        return self.edit.text().strip()


class ReviewPanel(QWidget):
    accepted = Signal()
    discarded = Signal()
    remember_name = Signal(str, str)  # (old, new): user wants this folder name from now on

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.plan: Plan | None = None
        self._icons = QFileIconProvider()
        self._icon_cache: dict[str, QIcon] = {}
        self._building = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        title_row = QHBoxLayout()
        title = QLabel("Revisar cambios")
        title.setObjectName("Heading")
        self.summary = QLabel()
        self.summary.setObjectName("Muted")
        title_row.addWidget(title)
        title_row.addSpacing(8)
        title_row.addWidget(self.summary)
        title_row.addStretch()
        self.expand_button = QPushButton("Contraer todo")
        self.expand_button.clicked.connect(self._toggle_expand)
        title_row.addWidget(self.expand_button)
        layout.addLayout(title_row)

        self.notice = QLabel()
        self.notice.setObjectName("Notice")
        self.notice.setWordWrap(True)
        self.notice.hide()
        layout.addWidget(self.notice)

        card = QFrame()
        card.setObjectName("Card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(1, 1, 1, 1)
        card_layout.setSpacing(0)

        header = QFrame()
        header.setObjectName("CardHeader")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(14, 10, 14, 10)
        self.root_label = QLabel()
        self.root_label.setStyleSheet("font-family: 'Cascadia Mono', Consolas, monospace;")
        hint = QLabel("Clic derecho: cambiar destino  ·  Doble clic en una carpeta: renombrar")
        hint.setObjectName("Muted")
        self.stats = QLabel()
        self.stats.setObjectName("Badge")
        header_layout.addWidget(self.root_label, 1)
        header_layout.addWidget(hint)
        header_layout.addSpacing(12)
        header_layout.addWidget(self.stats)
        card_layout.addWidget(header)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(4)
        self.tree.setHeaderLabels(["Elemento", "", "Motivo", "Tamaño"])
        self.tree.setUniformRowHeights(True)
        self.tree.setAnimated(True)
        self.tree.setIndentation(22)
        self.tree.setExpandsOnDoubleClick(False)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        head = self.tree.header()
        head.setStretchLastSection(False)
        head.setSectionResizeMode(COL_NAME, QHeaderView.Stretch)
        for col in (COL_COUNT, COL_REASON, COL_SIZE):
            head.setSectionResizeMode(col, QHeaderView.ResizeToContents)
        self.tree.itemChanged.connect(self._on_item_changed)
        self.tree.itemDoubleClicked.connect(self._on_double_click)
        self.tree.customContextMenuRequested.connect(self._open_menu)
        # Collapsed rows are ignored when sizing columns: resize again on expand.
        self.tree.itemExpanded.connect(lambda _item: self.tree.resizeColumnToContents(COL_REASON))
        card_layout.addWidget(self.tree)
        layout.addWidget(card, 1)

        footer = QHBoxLayout()
        self.selection_label = QLabel()
        self.selection_label.setObjectName("Muted")
        footer.addWidget(self.selection_label)
        footer.addStretch()
        discard = QPushButton("Descartar")
        discard.clicked.connect(self.discarded.emit)
        self.accept_button = QPushButton()
        self.accept_button.setObjectName("Merge")
        self.accept_button.clicked.connect(self.accepted.emit)
        footer.addWidget(discard)
        footer.addWidget(self.accept_button)
        layout.addLayout(footer)

    # ------------------------------------------------------------------ build
    def set_plan(self, plan: Plan, *, keep_view: bool = False) -> None:
        collapsed = self._collapsed_groups() if keep_view else set()
        scroll = self.tree.verticalScrollBar().value() if keep_view else 0
        unchanged_open = keep_view and self._unchanged_expanded()

        self.plan = plan
        self._building = True
        self.tree.setUpdatesEnabled(False)
        self.tree.clear()

        bold = QFont(self.tree.font())
        bold.setBold(True)
        green = QBrush(QColor(COLORS["green"]))
        muted = QBrush(QColor(COLORS["muted"]))
        index_of = {id(move): i for i, move in enumerate(plan.moves)}

        for folder, moves in plan.by_folder().items():
            group = QTreeWidgetItem(self.tree)
            group.setText(COL_NAME, f"{folder.as_posix()}/")
            group.setData(COL_NAME, GROUP_ROLE, folder.as_posix())
            group.setFont(COL_NAME, bold)
            group.setIcon(COL_NAME, self._icons.icon(QFileIconProvider.Folder))
            group.setToolTip(COL_NAME, "Doble clic para renombrar")
            group.setText(COL_COUNT, f"+{len(moves)}")
            group.setForeground(COL_COUNT, green)
            group.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsAutoTristate)

            for move in sorted(moves, key=lambda m: (not m.is_dir, m.source.name.lower())):
                item = QTreeWidgetItem(group)
                item.setData(COL_NAME, MOVE_ROLE, index_of[id(move)])
                item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsSelectable)
                item.setCheckState(COL_NAME, Qt.Checked if move.selected else Qt.Unchecked)
                item.setIcon(COL_NAME, self._icon_for(move.source, move.is_dir))
                item.setText(COL_NAME, self._move_label(move))
                item.setToolTip(COL_NAME, self._move_tooltip(move))
                item.setText(COL_REASON, move.reason)
                item.setText(COL_SIZE, "carpeta entera" if move.is_dir else self._size(move.source))
                for col in (COL_REASON, COL_SIZE):
                    item.setForeground(col, muted)
                item.setTextAlignment(COL_SIZE, Qt.AlignRight | Qt.AlignVCenter)
                self._paint(item, move)

        if plan.unchanged:
            rest = QTreeWidgetItem(self.tree)
            rest.setText(COL_NAME, f"Sin cambios ({len(plan.unchanged)})")
            rest.setToolTip(COL_NAME, "Clic derecho en un elemento para elegir tú a dónde va")
            rest.setForeground(COL_NAME, muted)
            rest.setFlags(Qt.ItemIsEnabled)
            for path in sorted(plan.unchanged, key=lambda p: (not p.is_dir(), p.name.lower())):
                child = QTreeWidgetItem(rest)
                child.setData(COL_NAME, UNCHANGED_ROLE, str(path))
                is_dir = path.is_dir()
                child.setText(COL_NAME, f"{path.name}/" if is_dir else path.name)
                child.setIcon(COL_NAME, self._icon_for(path, is_dir))
                default = "se queda donde está" if is_dir else "sin categoría"
                child.setText(COL_REASON, plan.unchanged_reasons.get(path, default))
                child.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                for col in range(4):
                    child.setForeground(col, muted)

        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            is_rest = top.data(COL_NAME, GROUP_ROLE) is None
            top.setExpanded(unchanged_open if is_rest else top.text(COL_NAME) not in collapsed)
        self.expand_button.setText("Contraer todo")
        self.tree.setUpdatesEnabled(True)
        self.tree.verticalScrollBar().setValue(scroll)

        folders = len(plan.by_folder())
        source = "Propuesta de Gemini" if plan.strategy == "gemini" else "Ordenado por tipo"
        self.summary.setText(f"{source} · {plural(len(plan), 'cambio')} en {plural(folders, 'carpeta')}")
        self.root_label.setText(str(plan.root))
        self._building = False
        self._refresh_counts()

    def set_notice(self, text: str) -> None:
        self.notice.setText("\n".join(f"ⓘ  {line}" for line in text.splitlines() if line.strip()))
        self.notice.setVisible(bool(text))

    @staticmethod
    def _move_label(move: Move) -> str:
        name = f"{move.source.name}/" if move.is_dir else move.source.name
        if move.destination.name != move.source.name:
            return f"+ {name}  →  {move.destination.name}{'/' if move.is_dir else ''}"
        return f"+ {name}"

    @staticmethod
    def _move_tooltip(move: Move) -> str:
        lines = [str(move.source), f"→ {move.destination}"]
        if move.destination.name != move.source.name:
            lines.append(f"Ya existe «{move.source.name}» en el destino: se guardará como «{move.destination.name}»")
        if move.is_dir:
            lines.append("La carpeta se mueve entera, con todo lo que tiene dentro.")
        return "\n".join(lines)

    # ------------------------------------------------------------ edit plan
    def _open_menu(self, pos) -> None:
        item = self.tree.itemAt(pos)
        if item is None or self.plan is None:
            return
        menu = QMenu(self)
        move_index = item.data(COL_NAME, MOVE_ROLE)
        group = item.data(COL_NAME, GROUP_ROLE)
        unchanged = item.data(COL_NAME, UNCHANGED_ROLE)

        if move_index is not None:
            move = self.plan.moves[move_index]
            current = move.folder.relative_to(self.plan.root).as_posix()
            self._add_destinations(menu, exclude=current, on_pick=lambda f, m=move: self._move_to(m, f))
            if move.selected:
                menu.addAction("No mover", lambda: item.setCheckState(COL_NAME, Qt.Unchecked))
        elif unchanged is not None:
            path = Path(unchanged)
            self._add_destinations(menu, exclude=None, on_pick=lambda f, p=path: self._add(p, f))
        elif group is not None:
            menu.addAction("Renombrar carpeta…", lambda: self._rename(group))
        else:
            return
        menu.exec(self.tree.viewport().mapToGlobal(pos))

    def _add_destinations(self, menu: QMenu, exclude: str | None, on_pick) -> None:
        submenu = menu.addMenu("Mover a")
        for folder in self.plan.by_folder():
            name = folder.as_posix()
            if name != exclude:
                submenu.addAction(f"{name}/", lambda n=name: on_pick(n))
        if submenu.actions():
            submenu.addSeparator()
        submenu.addAction("Nueva carpeta…", lambda: self._ask_new_folder(on_pick))

    def _ask_new_folder(self, on_pick) -> None:
        name, ok = QInputDialog.getText(
            self, "Nueva carpeta", "Nombre de la carpeta (puedes usar / para subcarpetas, p. ej. Clase/Redes):"
        )
        if ok and name.strip():
            on_pick(name.strip())

    def _move_to(self, move: Move, folder: str) -> None:
        problem = change_folder(self.plan, move, folder)
        if self._report(problem):
            move.reason = CHOSEN_BY_USER
            self.set_plan(self.plan, keep_view=True)

    def _add(self, path: Path, folder: str) -> None:
        if self._report(add_move(self.plan, path, folder, CHOSEN_BY_USER)):
            self.set_plan(self.plan, keep_view=True)

    def _rename(self, group: str) -> None:
        dialog = RenameDialog(self, group)
        if dialog.exec() != QDialog.Accepted or not dialog.name() or dialog.name() == group:
            return
        new = dialog.name()
        if self._report(rename_folder(self.plan, Path(group), new)):
            if dialog.remember.isVisible() and dialog.remember.isChecked() and "/" not in new:
                self.remember_name.emit(group, new)
            self.set_plan(self.plan, keep_view=True)

    def _report(self, problem: str | None) -> bool:
        if problem:
            QMessageBox.warning(self, "No se puede", problem[0].upper() + problem[1:] + ".")
            return False
        return True

    def _on_double_click(self, item: QTreeWidgetItem, _column: int) -> None:
        group = item.data(COL_NAME, GROUP_ROLE)
        if group is not None:
            self._rename(group)

    # ---------------------------------------------------------------- events
    def _on_item_changed(self, item: QTreeWidgetItem, column: int) -> None:
        if self._building or column != COL_NAME or self.plan is None:
            return
        index = item.data(COL_NAME, MOVE_ROLE)
        if index is None:
            return  # a folder row: Qt updates its children, which land here
        move = self.plan.moves[index]
        move.selected = item.checkState(COL_NAME) == Qt.Checked
        self._paint(item, move)
        self._refresh_counts()

    @staticmethod
    def _paint(item: QTreeWidgetItem, move: Move) -> None:
        """Green for a move, amber for a rename, grey and struck through if unticked."""
        font = item.font(COL_NAME)
        font.setStrikeOut(not move.selected)
        font.setBold(move.is_dir)
        item.setFont(COL_NAME, font)
        if not move.selected:
            color = COLORS["muted"]
        elif move.destination.name != move.source.name:
            color = COLORS["amber"]
        else:
            color = COLORS["green"]
        item.setForeground(COL_NAME, QBrush(QColor(color)))

    def _refresh_counts(self) -> None:
        if self.plan is None:
            return
        selected = len(self.plan.selected_moves)
        total = len(self.plan)
        self.stats.setText(f"+{selected}")
        self.selection_label.setText(f"{selected} de {total} cambios seleccionados")
        self.accept_button.setText(f"Aceptar {plural(selected, 'cambio')}")
        self.accept_button.setEnabled(selected > 0)

    def _toggle_expand(self) -> None:
        if self.expand_button.text() == "Contraer todo":
            self.tree.collapseAll()
            self.expand_button.setText("Expandir todo")
        else:
            self.tree.expandAll()
            self.expand_button.setText("Contraer todo")

    def _collapsed_groups(self) -> set[str]:
        return {
            self.tree.topLevelItem(i).text(COL_NAME)
            for i in range(self.tree.topLevelItemCount())
            if not self.tree.topLevelItem(i).isExpanded()
        }

    def _unchanged_expanded(self) -> bool:
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            if top.data(COL_NAME, GROUP_ROLE) is None:
                return top.isExpanded()
        return False

    # Asking Windows for a file's icon is slow, so icons are cached per
    # extension. Shortcuts and programs keep their own icon (each one differs).
    _OWN_ICON = {".lnk", ".url", ".exe", ".ico"}

    def _icon_for(self, path: Path, is_dir: bool = False) -> QIcon:
        if is_dir:
            return self._icons.icon(QFileIconProvider.Folder)
        suffix = path.suffix.lower()
        key = str(path) if suffix in self._OWN_ICON else suffix
        icon = self._icon_cache.get(key)
        if icon is None:
            icon = self._icons.icon(QFileInfo(str(path)))
            self._icon_cache[key] = icon
        return icon

    @staticmethod
    def _size(path: Path) -> str:
        try:
            return human_size(path.stat().st_size)
        except OSError:
            return ""
