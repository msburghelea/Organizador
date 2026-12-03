"""The review screen: a "Files changed" view, like a GitHub pull request.

Every proposed move has a checkbox, and every destination folder has a
checkbox that toggles all of its files. Nothing is moved until the user
presses "Aceptar cambios".
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QFileInfo, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QIcon
from PySide6.QtWidgets import (
    QFileIconProvider,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..core.models import Plan
from .format import human_size, plural
from .theme import COLORS

MOVE_INDEX = Qt.UserRole
COL_NAME, COL_FROM, COL_REASON, COL_SIZE = range(4)


class ReviewPanel(QWidget):
    accepted = Signal()
    discarded = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.plan: Plan | None = None
        self._icons = QFileIconProvider()
        self._icon_cache: dict[str, QIcon] = {}
        self._building = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        # Title row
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

        # Card with header + tree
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
        self.stats = QLabel()
        self.stats.setObjectName("Badge")
        header_layout.addWidget(self.root_label, 1)
        header_layout.addWidget(self.stats)
        card_layout.addWidget(header)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(4)
        self.tree.setHeaderLabels(["Archivo", "Desde", "Motivo", "Tamaño"])
        self.tree.setUniformRowHeights(True)
        self.tree.setAnimated(True)
        self.tree.setIndentation(22)
        head = self.tree.header()
        head.setStretchLastSection(False)
        head.setSectionResizeMode(COL_NAME, QHeaderView.Stretch)
        head.setSectionResizeMode(COL_FROM, QHeaderView.ResizeToContents)
        head.setSectionResizeMode(COL_REASON, QHeaderView.ResizeToContents)
        head.setSectionResizeMode(COL_SIZE, QHeaderView.ResizeToContents)
        self.tree.itemChanged.connect(self._on_item_changed)
        card_layout.addWidget(self.tree)
        layout.addWidget(card, 1)

        # Footer, like the merge box of a pull request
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
    def set_plan(self, plan: Plan) -> None:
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
            group.setFont(COL_NAME, bold)
            group.setIcon(COL_NAME, self._icons.icon(QFileIconProvider.Folder))
            group.setText(COL_FROM, f"+{len(moves)}")
            group.setForeground(COL_FROM, green)
            group.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsAutoTristate)
            group.setFirstColumnSpanned(False)

            for move in moves:
                item = QTreeWidgetItem(group)
                item.setData(COL_NAME, MOVE_INDEX, index_of[id(move)])
                item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsSelectable)
                item.setCheckState(COL_NAME, Qt.Checked if move.selected else Qt.Unchecked)
                item.setIcon(COL_NAME, self._icon_for(move.source))

                if move.destination.name != move.source.name:
                    item.setText(COL_NAME, f"+ {move.source.name}  →  {move.destination.name}")
                    item.setToolTip(
                        COL_NAME,
                        f"Ya existe «{move.source.name}» en el destino: se guardará como «{move.destination.name}»",
                    )
                else:
                    item.setText(COL_NAME, f"+ {move.source.name}")
                    item.setToolTip(COL_NAME, str(move.source))
                self._paint(item, move)

                origin = move.source.parent.relative_to(plan.root).as_posix()
                item.setText(COL_FROM, "raíz" if origin == "." else f"{origin}/")
                item.setText(COL_REASON, move.reason)
                item.setText(COL_SIZE, self._size(move.source))
                for col in (COL_FROM, COL_REASON, COL_SIZE):
                    item.setForeground(col, muted)
                item.setTextAlignment(COL_SIZE, Qt.AlignRight | Qt.AlignVCenter)

        if plan.unchanged:
            rest = QTreeWidgetItem(self.tree)
            rest.setText(COL_NAME, f"Sin cambios ({len(plan.unchanged)})")
            rest.setForeground(COL_NAME, muted)
            rest.setFlags(Qt.ItemIsEnabled)
            for path in plan.unchanged:
                child = QTreeWidgetItem(rest)
                child.setText(COL_NAME, path.name)
                child.setIcon(COL_NAME, self._icon_for(path))
                child.setFlags(Qt.ItemIsEnabled)
                for col in range(4):
                    child.setForeground(col, muted)

        self.tree.expandAll()
        if plan.unchanged:
            self.tree.topLevelItem(self.tree.topLevelItemCount() - 1).setExpanded(False)
        self.expand_button.setText("Contraer todo")
        self.tree.setUpdatesEnabled(True)

        folders = len(plan.by_folder())
        self.summary.setText(f"{plural(len(plan), 'cambio')} en {plural(folders, 'carpeta')}")
        self.root_label.setText(str(plan.root))
        self._building = False
        self._refresh_counts()

    def set_notice(self, text: str) -> None:
        self.notice.setText("\n".join(f"ⓘ  {line}" for line in text.splitlines() if line.strip()))
        self.notice.setVisible(bool(text))

    # ---------------------------------------------------------------- events
    def _on_item_changed(self, item: QTreeWidgetItem, column: int) -> None:
        if self._building or column != COL_NAME or self.plan is None:
            return
        index = item.data(COL_NAME, MOVE_INDEX)
        if index is None:
            return  # a folder row: Qt updates its children, which land here
        move = self.plan.moves[index]
        move.selected = item.checkState(COL_NAME) == Qt.Checked
        self._paint(item, move)
        self._refresh_counts()

    @staticmethod
    def _paint(item: QTreeWidgetItem, move) -> None:
        """Green for a move, amber for a rename, grey and struck through if unticked."""
        font = item.font(COL_NAME)
        font.setStrikeOut(not move.selected)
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

    # Asking Windows for a file's icon is slow, so icons are cached per
    # extension. Shortcuts and programs keep their own icon (each one differs).
    _OWN_ICON = {".lnk", ".url", ".exe", ".ico"}

    def _icon_for(self, path: Path) -> QIcon:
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
