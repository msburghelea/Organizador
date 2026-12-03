"""Main window: choose a folder and a mode on the left, review on the right."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMenu,
    QPlainTextEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.executor import ExecutionResult, apply_plan, undo
from ..core.history import last_undoable
from ..core.models import Plan
from ..core.paths import public_desktop_items, special_folder
from ..core.scanner import ScanResult, scan
from ..core.settings import load_settings, save_settings
from ..ai.base import AIError
from ..ai.gemini import GeminiProvider
from ..ai.secrets import get_api_key
from ..strategies.ai import AIStrategy
from .ai_dialog import AISettingsDialog
from ..strategies.by_extension import ExtensionStrategy
from .format import plural
from .review import ReviewPanel
from .workers import TaskRunner

QUICK_FOLDERS = [("Escritorio", "desktop"), ("Descargas", "downloads"), ("Documentos", "documents")]
AI_EXAMPLES = [
    "Separa lo de clase por asignatura y lo demás por tipo",
    "Juegos por plataforma (Steam, Epic, Riot…) y apps por uso: programación, diseño, comunicación",
    "Agrupa por proyecto o tema, no por tipo de archivo",
    "Fotos y vídeos por año; documentos en Personal y Trabajo",
    "Deja los accesos directos que más uso y ordena el resto",
]


class ModeCard(QFrame):
    """A selectable card with a title and a short description."""

    toggled = Signal(bool)

    def __init__(self, title: str, description: str, group: QButtonGroup) -> None:
        super().__init__()
        self.setObjectName("ModeCard")
        self.setCursor(Qt.PointingHandCursor)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(2)
        self.radio = QRadioButton(title)
        self.radio.setStyleSheet("font-weight: 600;")
        group.addButton(self.radio)
        self.description = QLabel(description)
        self.description.setObjectName("Muted")
        self.description.setWordWrap(True)
        self.description.setContentsMargins(23, 0, 0, 0)
        layout.addWidget(self.radio)
        layout.addWidget(self.description)
        self.radio.toggled.connect(self._on_toggled)

    def _on_toggled(self, checked: bool) -> None:
        self.setProperty("selected", checked)
        self.style().unpolish(self)
        self.style().polish(self)
        self.toggled.emit(checked)

    def setEnabled(self, enabled: bool) -> None:  # noqa: N802 (Qt naming)
        super().setEnabled(enabled)
        self.setProperty("enabled", enabled)
        self.setCursor(Qt.PointingHandCursor if enabled else Qt.ArrowCursor)
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self.isEnabled():
            self.radio.setChecked(True)
        super().mousePressEvent(event)


class MessagePage(QWidget):
    """Centered icon + title + text, used for the empty and the done states."""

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
        self.errors.setMaximumHeight(160)
        self.errors.setMaximumWidth(620)
        self.errors.hide()
        self.buttons = QHBoxLayout()
        self.buttons.addStretch()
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

    def show_errors(self, errors: list[str]) -> None:
        self.errors.addItems(errors)
        self.errors.setVisible(bool(errors))

    def add_button(self, text: str, callback, object_name: str = "") -> None:
        button = QPushButton(text)
        if object_name:
            button.setObjectName(object_name)
        button.clicked.connect(callback)
        self._button_widgets.append(button)
        self._recenter()

    def _recenter(self) -> None:
        """Lay out the buttons as: stretch, buttons..., stretch."""
        while self.buttons.count():
            self.buttons.takeAt(0)
        self.buttons.addStretch()
        for button in self._button_widgets:
            self.buttons.addWidget(button)
        self.buttons.addStretch()


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Organizador")
        self.resize(1180, 720)
        self.setMinimumSize(900, 560)

        self.root: Path | None = None
        self.plan: Plan | None = None
        self.tasks = TaskRunner()
        self.settings = load_settings()
        self._public_items: list[Path] = []

        central = QWidget()
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_sidebar())

        self.stack = QStackedWidget()
        self.message_page = MessagePage()
        self.review = ReviewPanel()
        self.review.accepted.connect(self.apply_current_plan)
        self.review.discarded.connect(self.discard_plan)
        self.review.remember_name.connect(self.remember_folder_name)
        self.stack.addWidget(self.message_page)
        self.stack.addWidget(self.review)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        self.statusBar().showMessage("Listo")
        self.show_welcome()
        self.refresh_undo_button()
        self.choose_quick_folder("desktop")

    # --------------------------------------------------------------- sidebar
    def _build_sidebar(self) -> QFrame:
        # The options scroll when the window is short (laptops with display
        # scaling); the action buttons below them always stay visible.
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(320)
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
        self._sidebar_scroll = scroll

        title = QLabel("Organizador")
        title.setObjectName("Title")
        subtitle = QLabel("Ordena tus carpetas y revisa cada cambio antes de aplicarlo.")
        subtitle.setObjectName("Muted")
        subtitle.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(subtitle)

        layout.addWidget(self._section("1 · Carpeta"))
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

        layout.addWidget(self._section("2 · Modo"))
        self.mode_group = QButtonGroup(self)
        self.auto_card = ModeCard("Automático", "Agrupa por tipo: imágenes, documentos, vídeos…", self.mode_group)
        self.ai_card = ModeCard("Con IA (Gemini)", "Escribe cómo lo quieres y Gemini propone el orden.", self.mode_group)
        self.auto_card.radio.setChecked(True)
        layout.addWidget(self.auto_card)
        layout.addWidget(self.ai_card)
        layout.addWidget(self._build_ai_panel())
        self.ai_card.toggled.connect(self._on_mode_changed)

        layout.addWidget(self._section("Opciones"))
        self.shortcuts_check = QCheckBox("Ordenar accesos directos (juegos y apps)")
        self.shortcuts_check.setChecked(True)
        self.shortcuts_check.setToolTip("Los separa en «Juegos», «Aplicaciones» y «Enlaces web» según a dónde apuntan")
        self.others_check = QCheckBox("Mover lo desconocido a «Otros»")
        self.others_check.setToolTip("Los archivos con una extensión sin categoría van a la carpeta «Otros»")
        self.others_check.setChecked(True)
        layout.addWidget(self.shortcuts_check)
        self.folders_check = QCheckBox("Ordenar carpetas según su contenido")
        self.folders_check.setChecked(True)
        self.folders_check.setToolTip(
            "Mira dentro de cada carpeta para proponer a dónde va, pero la mueve entera:\n"
            "nunca separa lo que hay dentro (una web sigue con sus imágenes)."
        )
        layout.addWidget(self.folders_check)
        layout.addWidget(self.others_check)

        layout.addStretch()
        actions = QVBoxLayout()
        actions.setContentsMargins(20, 0, 20, 0)
        actions.setSpacing(8)
        self.analyze_button = QPushButton("Analizar carpeta")
        self.analyze_button.setObjectName("Primary")
        self.analyze_button.setMinimumHeight(36)
        self.analyze_button.clicked.connect(self.analyze)
        actions.addWidget(self.analyze_button)
        self.undo_button = QPushButton("Deshacer última organización")
        self.undo_button.clicked.connect(self.undo_last)
        actions.addWidget(self.undo_button)
        outer.addLayout(actions)
        return sidebar

    def _build_ai_panel(self) -> QWidget:
        self.ai_panel = QWidget()
        self.ai_panel.setObjectName("AIPanel")
        panel = QVBoxLayout(self.ai_panel)
        panel.setContentsMargins(0, 2, 0, 0)
        panel.setSpacing(6)
        self.ai_text = QPlainTextEdit()
        self.ai_text.setPlaceholderText("Ej.: Separa lo de clase por asignatura y los juegos por plataforma")
        self.ai_text.setFixedHeight(78)
        self.ai_text.setTabChangesFocus(True)
        if self.settings.recent_instructions:
            self.ai_text.setPlainText(self.settings.recent_instructions[0])
        panel.addWidget(self.ai_text)

        row = QHBoxLayout()
        row.setSpacing(6)
        examples = QPushButton("Ejemplos ▾")
        examples.clicked.connect(lambda: self._examples_menu().exec(examples.mapToGlobal(examples.rect().bottomLeft())))
        configure = QPushButton("Configurar IA")
        configure.clicked.connect(self.configure_ai)
        row.addWidget(examples)
        row.addWidget(configure)
        panel.addLayout(row)

        self.ai_status = QLabel()
        self.ai_status.setObjectName("Muted")
        self.ai_status.setWordWrap(True)
        panel.addWidget(self.ai_status)
        self.ai_panel.hide()
        self._refresh_ai_status()
        return self.ai_panel

    def _examples_menu(self) -> QMenu:
        menu = QMenu(self)
        recent = [t for t in self.settings.recent_instructions if t not in AI_EXAMPLES]
        if recent:
            menu.addSection("Recientes")
            for text in recent:
                menu.addAction(text[:70] + ("…" if len(text) > 70 else ""), lambda t=text: self.ai_text.setPlainText(t))
            menu.addSection("Ejemplos")
        for text in AI_EXAMPLES:
            menu.addAction(text, lambda t=text: self.ai_text.setPlainText(t))
        return menu

    def _on_mode_changed(self, ai: bool) -> None:
        self.ai_panel.setVisible(ai)
        self.others_check.setVisible(not ai)  # only meaningful for the automatic rules
        self.analyze_button.setText("Analizar con Gemini" if ai else "Analizar carpeta")
        if ai:
            self.ai_text.setFocus()
            # Wait until the panel is laid out, then scroll so it is fully visible.
            QTimer.singleShot(0, lambda: self._sidebar_scroll.ensureWidgetVisible(self.ai_status))

    def _refresh_ai_status(self) -> None:
        if get_api_key():
            self.ai_status.setText(f"● Conectado · {self.settings.ai_model}")
            self.ai_status.setStyleSheet("color: #3fb950;")
        else:
            self.ai_status.setText("● Falta la clave de API: pulsa «Configurar IA»")
            self.ai_status.setStyleSheet("color: #d29922;")

    def configure_ai(self) -> bool:
        dialog = AISettingsDialog(self, self.settings)
        accepted = dialog.exec() == AISettingsDialog.Accepted
        if accepted:
            self._save_settings()
        self._refresh_ai_status()
        return accepted

    def _save_settings(self) -> None:
        try:
            save_settings(self.settings)
        except OSError as exc:
            QMessageBox.warning(self, "Organizador", f"No se han podido guardar los ajustes:\n{exc}")

    @staticmethod
    def _section(text: str) -> QLabel:
        label = QLabel(text.upper())
        label.setObjectName("Section")
        return label

    # --------------------------------------------------------- folder choice
    def choose_quick_folder(self, key: str) -> None:
        self.set_root(special_folder(key))
        self._quick_buttons[key].setChecked(True)

    def choose_other_folder(self) -> None:
        start = str(self.root) if self.root else str(Path.home())
        chosen = QFileDialog.getExistingDirectory(self, "Elige la carpeta que quieres organizar", start)
        if chosen:
            self.set_root(Path(chosen))
        elif self.root is None:
            self._other_button.setChecked(False)

    def set_root(self, root: Path) -> None:
        self.root = root
        metrics = QFontMetrics(self.path_label.font())
        self.path_label.setText(metrics.elidedText(str(root), Qt.ElideMiddle, 262))
        self.path_label.setToolTip(str(root))
        if self.stack.currentWidget() is self.review:
            self.discard_plan()

    # -------------------------------------------------------------- actions
    def analyze(self) -> None:
        if self.root is None:
            return
        if not self.root.is_dir():
            QMessageBox.warning(self, "Organizador", f"La carpeta no existe:\n{self.root}")
            return
        if self.ai_card.radio.isChecked():
            self.analyze_with_ai()
            return
        root = self.root
        shortcuts = self.shortcuts_check.isChecked()
        with_folders = self.folders_check.isChecked()
        strategy = ExtensionStrategy(
            move_unknown=self.others_check.isChecked(), folder_names=self.settings.folder_names
        )
        self._public_items = public_desktop_items() if self._is_desktop(root) else []

        def work() -> tuple[Plan, ScanResult]:
            scanned = scan(root, include_shortcuts=shortcuts)
            if with_folders:
                return strategy.plan(root, scanned.files + scanned.folders), scanned
            plan = strategy.plan(root, scanned.files)
            for folder in scanned.folders:  # listed in the review as "left alone"
                plan.unchanged.append(folder.path)
                plan.unchanged_reasons[folder.path] = "carpeta (opción desactivada)"
            return plan, scanned

        self._set_busy(True, "Analizando…")
        self.tasks.run(work, self._show_plan, self._show_error)

    def analyze_with_ai(self) -> None:
        if not get_api_key() and not self.configure_ai():
            return
        try:
            provider = GeminiProvider(get_api_key(), self.settings.ai_model)
        except AIError as exc:
            QMessageBox.warning(self, "Gemini", str(exc))
            return

        root = self.root
        instructions = self.ai_text.toPlainText().strip()
        shortcuts = self.shortcuts_check.isChecked()
        with_folders = self.folders_check.isChecked()
        hints = ExtensionStrategy(folder_names=self.settings.folder_names)
        self.settings.remember_instructions(instructions)
        self._save_settings()
        self._public_items = public_desktop_items() if self._is_desktop(root) else []

        def work(report) -> tuple[Plan, ScanResult]:
            scanned = scan(root, include_shortcuts=shortcuts)
            items = scanned.files + (scanned.folders if with_folders else [])
            strategy = AIStrategy(
                provider,
                instructions,
                existing_folders=[f.name for f in scanned.folders],
                hints=hints,
                progress=report,
            )
            plan = strategy.plan(root, items)
            if not with_folders:
                for folder in scanned.folders:
                    plan.unchanged.append(folder.path)
                    plan.unchanged_reasons[folder.path] = "carpeta (opción desactivada)"
            return plan, scanned

        self.message_page.show_message(
            "…", "Gemini está pensando", "Suele tardar unos segundos. No se mueve nada hasta que lo revises."
        )
        self.stack.setCurrentWidget(self.message_page)
        self._set_busy(True, "Preguntando a Gemini…")
        self.tasks.run(work, self._show_plan, self._show_error, on_progress=self.statusBar().showMessage)

    def _show_plan(self, outcome: tuple[Plan, ScanResult]) -> None:
        plan, scanned = outcome
        self._set_busy(False)
        self.plan = plan
        notice = "\n\n".join(filter(None, [self._scan_notice(scanned), self._public_desktop_notice()]))
        if not plan.moves:
            self.message_page.show_message("✓", "Todo en orden", "No hay nada que mover en esta carpeta.")
            if notice:
                self.message_page.text.setText(self.message_page.text.text() + "\n\n" + notice)
            self.stack.setCurrentWidget(self.message_page)
            self.statusBar().showMessage("Nada que organizar")
            return
        self.review.set_plan(plan)
        self.review.set_notice(notice)
        self.stack.setCurrentWidget(self.review)
        self.statusBar().showMessage(f"Plan listo: {plural(len(plan), 'cambio propuesto', 'cambios propuestos')}")

    def apply_current_plan(self) -> None:
        if self.plan is None or not self.plan.selected_moves:
            return
        plan = self.plan
        self._set_busy(True, "Moviendo archivos…")
        self.tasks.run(lambda: apply_plan(plan), self._show_result, self._show_error)

    def _show_result(self, result: ExecutionResult) -> None:
        self._set_busy(False)
        self.plan = None
        done, failed = len(result.done), len(result.failed)
        page = self.message_page
        if done:
            text = f"{plural(done, 'archivo organizado', 'archivos organizados')}."
            if failed:
                text += f" {plural(failed, 'no se ha podido mover', 'no se han podido mover')}:"
            page.show_message("✓", "Cambios aplicados", text, "#3fb950")
        else:
            page.show_message("!", "No se ha movido nada", "Ningún archivo se ha podido mover:", "#f85149")
        page.show_errors([f"{move.source.name} — {reason}" for move, reason in result.failed])
        if done:
            page.add_button("Deshacer", self.undo_last, "Danger")
        page.add_button("Analizar otra vez", self.analyze)
        self.stack.setCurrentWidget(page)
        self.refresh_undo_button()
        self.statusBar().showMessage("Cambios aplicados. Puedes deshacerlos cuando quieras.")

    def remember_folder_name(self, old: str, new: str) -> None:
        self.settings.remember_rename(old, new)
        try:
            save_settings(self.settings)
        except OSError as exc:
            QMessageBox.warning(self, "Organizador", f"No se ha podido guardar el ajuste:\n{exc}")
            return
        self.statusBar().showMessage(f"A partir de ahora «{old}» se llamará «{new}»")

    def discard_plan(self) -> None:
        self.plan = None
        self.show_welcome()
        self.statusBar().showMessage("Cambios descartados, no se ha movido nada")

    def undo_last(self) -> None:
        journal = last_undoable()
        if journal is None:
            QMessageBox.information(self, "Organizador", "No hay nada que deshacer.")
            self.refresh_undo_button()
            return
        answer = QMessageBox.question(
            self,
            "Deshacer",
            f"Se devolverán {plural(len(journal.moves), 'archivo')} a su sitio en:\n{journal.root}\n\n¿Continuar?",
        )
        if answer != QMessageBox.Yes:
            return
        self._set_busy(True, "Deshaciendo…")
        self.tasks.run(lambda: undo(journal), self._show_undo_result, self._show_error)

    def _show_undo_result(self, result) -> None:
        self._set_busy(False)
        page = self.message_page
        page.show_message("↺", "Cambios deshechos", f"{plural(result.restored, 'archivo restaurado', 'archivos restaurados')}.")
        page.show_errors([f"{path} — {reason}" for path, reason in result.failed])
        page.add_button("Analizar otra vez", self.analyze)
        self.stack.setCurrentWidget(page)
        self.refresh_undo_button()
        self.statusBar().showMessage("Todo ha vuelto a su sitio")

    # --------------------------------------------------------------- helpers
    @staticmethod
    def _is_desktop(root: Path) -> bool:
        try:
            return root.resolve() == special_folder("desktop").resolve()
        except OSError:
            return False

    @staticmethod
    def _scan_notice(scanned: ScanResult) -> str:
        if not scanned.truncated:
            return ""
        return (
            f"La carpeta tiene muchísimos archivos: solo se muestran los primeros {len(scanned.files)}. "
            "Cuando apliques estos cambios, vuelve a analizar para ver el resto."
        )

    def _public_desktop_notice(self) -> str:
        items = self._public_items
        if not items:
            return ""
        names = ", ".join(p.stem for p in items[:4]) + ("…" if len(items) > 4 else "")
        return (
            f"{plural(len(items), 'acceso directo está', 'accesos directos están')} en el Escritorio público "
            f"de Windows ({names}). Windows exige permisos de administrador para moverlos, "
            "así que se quedan donde están."
        )

    def show_welcome(self) -> None:
        self.message_page.show_message(
            "🗂",
            "Elige una carpeta y pulsa «Analizar»",
            "Verás todos los cambios propuestos antes de que se mueva nada,\n"
            "y podrás aceptarlos o descartarlos uno a uno.",
        )
        self.stack.setCurrentWidget(self.message_page)

    def refresh_undo_button(self) -> None:
        self.undo_button.setEnabled(last_undoable() is not None)

    def _set_busy(self, busy: bool, message: str = "") -> None:
        self.analyze_button.setEnabled(not busy)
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
            self.show_welcome()
        QMessageBox.warning(self, "Organizador", message)
        self.statusBar().showMessage("No se ha podido completar")
