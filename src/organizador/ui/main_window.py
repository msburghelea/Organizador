"""Main window.

Flow: pick a folder (left) → its content appears with a box to say how to
sort it → review the proposed changes → apply (and undo if needed).
"""

from __future__ import annotations

from pathlib import Path

from collections import Counter

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QFontMetrics
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..ai.base import AIError
from ..ai.gemini import GeminiProvider
from ..ai.secrets import get_api_key
from ..core.executor import ExecutionResult, apply_plan, undo
from ..core.history import last_undoable
from ..core.models import Plan
from ..core.paths import public_desktop_items, special_folder
from ..core.scanner import ScanResult, scan
from ..core.settings import load_settings, save_settings
from ..strategies.ai import AIStrategy
from ..strategies.by_extension import ExtensionStrategy
from .ai_dialog import AISettingsDialog
from .format import plural
from .overview import FolderOverview, Overview, read_overview
from .review import ReviewPanel
from .workers import TaskRunner

QUICK_FOLDERS = [("Escritorio", "desktop"), ("Descargas", "downloads"), ("Documentos", "documents")]


class MessagePage(QWidget):
    """Centered icon + title + text, used while waiting and for results."""

    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 40, 40, 40)
        layout.addStretch()
        self.icon = QLabel()
        self.icon.setObjectName("BigIcon")
        self.icon.setAlignment(Qt.AlignCenter)
        self.title = QLabel()
        self.title.setObjectName("Heading")
        self.title.setAlignment(Qt.AlignCenter)
        self.text = QLabel()
        self.text.setObjectName("Muted")
        self.text.setAlignment(Qt.AlignCenter)
        self.text.setWordWrap(True)
        self.errors = QListWidget()
        self.errors.setMaximumHeight(230)
        self.errors.setMinimumWidth(460)
        self.errors.setMaximumWidth(620)
        self.errors.hide()
        self.buttons = QHBoxLayout()
        for widget in (self.icon, self.title, self.text):
            layout.addWidget(widget)
        layout.addSpacing(8)
        layout.addWidget(self.errors, 0, Qt.AlignHCenter)
        layout.addSpacing(8)
        layout.addLayout(self.buttons)
        layout.addStretch()
        self._button_widgets: list[QPushButton] = []

    def show_message(self, icon: str, title: str, text: str, color: str | None = None) -> None:
        self.icon.setText(icon)
        self.icon.setStyleSheet(f"color: {color};" if color else "")
        self.title.setText(title)
        self.text.setText(text)
        self.errors.clear()
        self.errors.hide()
        for button in self._button_widgets:
            button.deleteLater()
        self._button_widgets.clear()

    def show_list(self, lines: list[str]) -> None:
        self.errors.addItems(lines)
        self.errors.setVisible(bool(lines))

    def add_button(self, text: str, callback, object_name: str = "") -> None:
        button = QPushButton(text)
        if object_name:
            button.setObjectName(object_name)
        button.clicked.connect(callback)
        self._button_widgets.append(button)
        while self.buttons.count():  # stretch, buttons..., stretch
            self.buttons.takeAt(0)
        self.buttons.addStretch()
        for widget in self._button_widgets:
            self.buttons.addWidget(widget)
        self.buttons.addStretch()


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Organizador")
        self.resize(1180, 740)
        self.setMinimumSize(900, 560)

        self.root: Path | None = None
        self.plan: Plan | None = None
        self.tasks = TaskRunner()
        self.settings = load_settings()

        central = QWidget()
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_sidebar())

        self.stack = QStackedWidget()
        self.overview = FolderOverview()
        self.overview.auto_requested.connect(self.analyze_auto)
        self.overview.ai_requested.connect(self.analyze_with_ai)
        self.overview.configure_requested.connect(self.configure_ai)
        self.overview.refresh_requested.connect(self.load_overview)
        self.overview.open_requested.connect(self.open_in_explorer)
        self.overview.navigate_requested.connect(self.navigate)
        self.overview.set_recent(self.settings.recent_instructions)
        self.message_page = MessagePage()
        self.review = ReviewPanel()
        self.review.accepted.connect(self.apply_current_plan)
        self.review.discarded.connect(self.discard_plan)
        self.review.remember_name.connect(self.remember_folder_name)
        for page in (self.overview, self.message_page, self.review):
            self.stack.addWidget(page)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        self.statusBar().showMessage("Listo")
        self._refresh_ai_status()
        self.refresh_undo_button()
        self.choose_quick_folder("desktop")

    # --------------------------------------------------------------- sidebar
    def _build_sidebar(self) -> QFrame:
        # The options scroll when the window is short (laptops with display
        # scaling); the undo button below them always stays visible.
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(300)
        outer = QVBoxLayout(sidebar)
        outer.setContentsMargins(0, 0, 0, 16)
        outer.setSpacing(8)

        content = QWidget()
        content.setObjectName("SidebarContent")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(20, 22, 14, 8)
        layout.setSpacing(8)
        scroll = QScrollArea()
        scroll.setObjectName("SidebarScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)

        title = QLabel("Organizador")
        title.setObjectName("Title")
        subtitle = QLabel("Ordena tus carpetas y revisa cada cambio antes de aplicarlo.")
        subtitle.setObjectName("Muted")
        subtitle.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(subtitle)

        layout.addWidget(self._section("Carpeta"))
        grid = QGridLayout()
        grid.setSpacing(6)
        self.folder_buttons = QButtonGroup(self)
        self.folder_buttons.setExclusive(True)
        self._quick_buttons: dict[str, QPushButton] = {}
        for i, (label, key) in enumerate(QUICK_FOLDERS):
            button = QPushButton(label)
            button.setCheckable(True)
            button.clicked.connect(lambda _=False, k=key: self.choose_quick_folder(k))
            self.folder_buttons.addButton(button)
            self._quick_buttons[key] = button
            grid.addWidget(button, i // 2, i % 2)
        other = QPushButton("Otra…")
        other.setCheckable(True)
        other.clicked.connect(self.choose_other_folder)
        self.folder_buttons.addButton(other)
        self._other_button = other
        grid.addWidget(other, 1, 1)
        layout.addLayout(grid)
        self.path_label = QLabel("Ninguna carpeta elegida")
        self.path_label.setObjectName("Path")
        layout.addWidget(self.path_label)

        layout.addWidget(self._section("Al ordenar"))
        self.shortcuts_check = QCheckBox("Incluir accesos directos")
        self.shortcuts_check.setChecked(True)
        self.shortcuts_check.setToolTip("Juegos, aplicaciones y enlaces web, según a dónde apuntan")
        self.folders_check = QCheckBox("Incluir carpetas (se mueven enteras)")
        self.folders_check.setChecked(True)
        self.folders_check.setToolTip(
            "Mira dentro de cada carpeta para proponer a dónde va, pero la mueve entera:\n"
            "nunca separa lo que hay dentro (una web sigue con sus imágenes)."
        )
        self.others_check = QCheckBox("Por tipo: lo desconocido a «Otros»")
        self.others_check.setToolTip("Solo en «Ordenar por tipo»: las extensiones sin categoría van a «Otros»")
        self.others_check.setChecked(True)
        for check in (self.shortcuts_check, self.folders_check, self.others_check):
            layout.addWidget(check)

        layout.addWidget(self._section("Gemini"))
        configure = QPushButton("Configurar IA")
        configure.clicked.connect(self.configure_ai)
        layout.addWidget(configure)

        layout.addStretch()
        actions = QVBoxLayout()
        actions.setContentsMargins(20, 0, 20, 0)
        self.undo_button = QPushButton("Deshacer última organización")
        self.undo_button.clicked.connect(self.undo_last)
        actions.addWidget(self.undo_button)
        outer.addLayout(actions)
        return sidebar

    @staticmethod
    def _section(text: str) -> QLabel:
        label = QLabel(text.upper())
        label.setObjectName("Section")
        return label

    # --------------------------------------------------------- folder choice
    def choose_quick_folder(self, key: str) -> None:
        self._quick_buttons[key].setChecked(True)
        self.set_root(special_folder(key))

    def choose_other_folder(self) -> None:
        start = str(self.root) if self.root else str(Path.home())
        chosen = QFileDialog.getExistingDirectory(self, "Elige la carpeta que quieres organizar", start)
        if chosen:
            self.set_root(Path(chosen))
        else:
            self._restore_folder_button()

    def navigate(self, folder: Path) -> None:
        """Open another folder from the overview (double click, breadcrumb, up)."""
        if self.tasks.busy or not folder.is_dir():
            return
        self.set_root(folder)
        self._sync_folder_buttons()

    def _sync_folder_buttons(self) -> None:
        for key, button in self._quick_buttons.items():
            if self.root == special_folder(key):
                button.setChecked(True)
                return
        self._other_button.setChecked(True)

    def _restore_folder_button(self) -> None:
        for key, button in self._quick_buttons.items():
            if self.root and self.root == special_folder(key):
                button.setChecked(True)
                return

    def set_root(self, root: Path) -> None:
        self.root = root
        self.plan = None
        metrics = QFontMetrics(self.path_label.font())
        self.path_label.setText(metrics.elidedText(str(root), Qt.ElideMiddle, 240))
        self.path_label.setToolTip(str(root))
        self.load_overview()

    # --------------------------------------------------------------- overview
    def load_overview(self) -> None:
        """Show what is in the folder, with the box to say how to sort it."""
        if self.root is None:
            return
        self.stack.setCurrentWidget(self.overview)
        root = self.root
        if not root.is_dir():
            self.overview.set_loading(root)
            self.overview.summary.setText("Esta carpeta no existe o no se puede abrir.")
            return
        rules = self._rules()
        notices = [n for n in [self._public_desktop_notice(root)] if n]
        self.overview.set_loading(root)
        self.overview.set_busy(True)
        self.tasks.run(lambda: read_overview(root, rules, notices), self._show_overview, self._show_error)

    def _show_overview(self, overview: Overview) -> None:
        if overview.root != self.root:
            return  # the user picked another folder meanwhile
        self.overview.set_busy(False)
        self.overview.set_overview(overview)
        self.statusBar().showMessage(
            f"{plural(len(overview.files), 'archivo')} y {plural(len(overview.folders), 'carpeta')}"
        )

    # -------------------------------------------------------------- analyze
    def _rules(self) -> ExtensionStrategy:
        return ExtensionStrategy(move_unknown=self.others_check.isChecked(), folder_names=self.settings.folder_names)

    def analyze_auto(self) -> None:
        if not self._can_analyze():
            return
        root, rules = self.root, self._rules()
        shortcuts, with_folders = self.shortcuts_check.isChecked(), self.folders_check.isChecked()

        def work() -> Plan:
            scanned = scan(root, include_shortcuts=shortcuts)
            plan = rules.plan(root, scanned.files + (scanned.folders if with_folders else []))
            return self._leave_folders(plan, scanned, with_folders)

        self._set_busy(True, "Ordenando por tipo…")
        self.tasks.run(work, self._show_plan, self._show_error)

    def analyze_with_ai(self, instructions: str) -> None:
        if not self._can_analyze():
            return
        if not get_api_key() and not self.configure_ai():
            return
        try:
            provider = GeminiProvider(get_api_key(), self.settings.ai_model)
        except AIError as exc:
            QMessageBox.warning(self, "Gemini", str(exc))
            return

        root = self.root
        hints = ExtensionStrategy(folder_names=self.settings.folder_names)
        shortcuts, with_folders = self.shortcuts_check.isChecked(), self.folders_check.isChecked()
        self.settings.remember_instructions(instructions)
        self._save_settings()
        self.overview.set_recent(self.settings.recent_instructions)

        def work(report) -> Plan:
            scanned = scan(root, include_shortcuts=shortcuts)
            strategy = AIStrategy(
                provider,
                instructions,
                existing_folders=[f.name for f in scanned.folders],
                hints=hints,
                progress=report,
            )
            plan = strategy.plan(root, scanned.files + (scanned.folders if with_folders else []))
            return self._leave_folders(plan, scanned, with_folders)

        self.message_page.show_message(
            "…", "Gemini está pensando", "Suele tardar unos segundos. No se mueve nada hasta que lo revises."
        )
        self.stack.setCurrentWidget(self.message_page)
        self._set_busy(True, "Preguntando a Gemini…")
        self.tasks.run(work, self._show_plan, self._show_error, on_progress=self.statusBar().showMessage)

    @staticmethod
    def _leave_folders(plan: Plan, scanned: ScanResult, with_folders: bool) -> Plan:
        if not with_folders:
            for folder in scanned.folders:  # listed in the review as "left alone"
                plan.unchanged.append(folder.path)
                plan.unchanged_reasons[folder.path] = "carpeta (opción desactivada)"
        return plan

    def _can_analyze(self) -> bool:
        if self.root is None or self.tasks.busy or self.overview.project_locked:
            return False
        if not self.root.is_dir():
            QMessageBox.warning(self, "Organizador", f"La carpeta no existe:\n{self.root}")
            return False
        return True

    def _show_plan(self, plan: Plan) -> None:
        self._set_busy(False)
        self.plan = plan
        if not plan.moves:
            page = self.message_page
            page.show_message("✓", "Todo en orden", "No hay nada que mover con estas instrucciones.")
            page.add_button("Volver a la carpeta", self.load_overview)
            self.stack.setCurrentWidget(page)
            self.statusBar().showMessage("Nada que organizar")
            return
        self.review.set_plan(plan)
        self.review.set_notice(self._public_desktop_notice(plan.root))
        self.stack.setCurrentWidget(self.review)
        self.statusBar().showMessage(f"Plan listo: {plural(len(plan), 'cambio propuesto', 'cambios propuestos')}")

    # ---------------------------------------------------------------- apply
    def apply_current_plan(self) -> None:
        if self.plan is None or not self.plan.selected_moves:
            return
        plan = self.plan
        self._set_busy(True, "Moviendo archivos…")
        self.tasks.run(lambda: apply_plan(plan), self._show_result, self._show_error)

    def _show_result(self, result: ExecutionResult) -> None:
        self._set_busy(False)
        root = self.plan.root if self.plan else self.root
        self.plan = None
        done, failed = len(result.done), len(result.failed)
        page = self.message_page
        if done:
            text = f"{plural(done, 'elemento organizado', 'elementos organizados')} dentro de «{root.name}»."
            if failed:
                text += f" {plural(failed, 'no se ha podido mover', 'no se han podido mover')}."
            page.show_message("✓", "Cambios aplicados", text, "#3fb950")
        else:
            page.show_message("!", "No se ha movido nada", "Ningún elemento se ha podido mover:", "#f85149")
        # Where everything went, so the user can find it
        counts = Counter(move.destination.parent.relative_to(root).as_posix() for move in result.done)
        lines = [f"→  {folder}/   ({count})" for folder, count in sorted(counts.items(), key=lambda x: x[0].lower())]
        lines += [f"✗  {move.source.name} — {reason}" for move, reason in result.failed]
        page.show_list(lines)
        if done:
            page.add_button("Deshacer", self.undo_last, "Danger")
        page.add_button("Abrir en el Explorador", self.open_in_explorer)
        page.add_button("Ver la carpeta", self.load_overview, "Primary")
        self.stack.setCurrentWidget(page)
        self.refresh_undo_button()
        self.statusBar().showMessage("Cambios aplicados. Puedes deshacerlos cuando quieras.")

    def open_in_explorer(self) -> None:
        if self.root is not None and self.root.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.root)))

    def discard_plan(self) -> None:
        self.plan = None
        self.load_overview()
        self.statusBar().showMessage("Cambios descartados, no se ha movido nada")

    def remember_folder_name(self, old: str, new: str) -> None:
        self.settings.remember_rename(old, new)
        self._save_settings()
        self.statusBar().showMessage(f"A partir de ahora «{old}» se llamará «{new}»")

    def undo_last(self) -> None:
        journal = last_undoable()
        if journal is None:
            QMessageBox.information(self, "Organizador", "No hay nada que deshacer.")
            self.refresh_undo_button()
            return
        answer = QMessageBox.question(
            self,
            "Deshacer",
            f"Se devolverán {plural(len(journal.moves), 'elemento')} a su sitio en:\n{journal.root}\n\n¿Continuar?",
        )
        if answer != QMessageBox.Yes:
            return
        self._set_busy(True, "Deshaciendo…")
        self.tasks.run(lambda: undo(journal), self._show_undo_result, self._show_error)

    def _show_undo_result(self, result) -> None:
        self._set_busy(False)
        page = self.message_page
        restored = plural(result.restored, "elemento restaurado", "elementos restaurados")
        page.show_message("↺", "Cambios deshechos", f"{restored}.")
        page.show_list([f"✗  {path} — {reason}" for path, reason in result.failed])
        page.add_button("Ver la carpeta", self.load_overview, "Primary")
        self.stack.setCurrentWidget(page)
        self.refresh_undo_button()
        self.statusBar().showMessage("Todo ha vuelto a su sitio")

    # ------------------------------------------------------------- settings
    def configure_ai(self) -> bool:
        dialog = AISettingsDialog(self, self.settings)
        accepted = dialog.exec() == AISettingsDialog.Accepted
        if accepted:
            self._save_settings()
        self._refresh_ai_status()
        return accepted

    def _refresh_ai_status(self) -> None:
        self.overview.set_ai_status(bool(get_api_key()), self.settings.ai_model)

    def _save_settings(self) -> None:
        try:
            save_settings(self.settings)
        except OSError as exc:
            QMessageBox.warning(self, "Organizador", f"No se han podido guardar los ajustes:\n{exc}")

    # --------------------------------------------------------------- helpers
    @staticmethod
    def _public_desktop_notice(root: Path) -> str:
        try:
            if root.resolve() != special_folder("desktop").resolve():
                return ""
        except OSError:
            return ""
        items = public_desktop_items()
        if not items:
            return ""
        names = ", ".join(p.stem for p in items[:4]) + ("…" if len(items) > 4 else "")
        return (
            f"Además hay {plural(len(items), 'acceso directo', 'accesos directos')} en el Escritorio público "
            f"de Windows ({names}). Windows exige permisos de administrador para moverlos, así que no se tocan."
        )

    def refresh_undo_button(self) -> None:
        self.undo_button.setEnabled(last_undoable() is not None)

    def _set_busy(self, busy: bool, message: str = "") -> None:
        self.overview.set_busy(busy)
        self.review.accept_button.setEnabled(not busy and bool(self.plan and self.plan.selected_moves))
        self.undo_button.setEnabled(not busy and last_undoable() is not None)
        if message:
            self.statusBar().showMessage(message)
        if busy:
            self.setCursor(Qt.WaitCursor)
        else:
            self.unsetCursor()

    def _show_error(self, message: str) -> None:
        self._set_busy(False)
        if self.stack.currentWidget() is self.message_page:
            self.stack.setCurrentWidget(self.overview)
        QMessageBox.warning(self, "Organizador", message)
        self.statusBar().showMessage("No se ha podido completar")
