"""Settings dialog for the AI mode: API key, model and a connection test."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..ai.gemini import API_KEY_URL, DEFAULT_MODEL, RATE_LIMITS_URL, SUGGESTED_MODELS, GeminiProvider
from ..ai.secrets import delete_api_key, get_api_key, mask, set_api_key
from ..core.settings import Settings
from .theme import COLORS
from .workers import TaskRunner

PRIVACY_TEXT = (
    "Qué se envía a Gemini: los nombres, tamaños y fechas de los elementos, a dónde apuntan "
    "los accesos directos y un resumen de cada carpeta con unos pocos nombres de ejemplo. "
    "Nunca se lee ni se envía el contenido de tus archivos.<br><br>"
    "Con el plan gratuito, Google puede usar lo que envías para mejorar sus productos."
)


class AISettingsDialog(QDialog):
    def __init__(self, parent: QWidget, settings: Settings) -> None:
        super().__init__(parent)
        self.settings = settings
        self.tasks = TaskRunner()
        self.setWindowTitle("Configurar IA (Gemini)")
        self.setMinimumWidth(520)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(20, 18, 20, 18)

        title = QLabel("Gemini")
        title.setObjectName("Heading")
        layout.addWidget(title)

        layout.addWidget(self._label("Clave de API"))
        key_row = QHBoxLayout()
        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(QLineEdit.Password)
        stored = get_api_key()
        self.key_edit.setPlaceholderText(f"Guardada: {mask(stored)}" if stored else "Pega aquí tu clave de Google AI Studio")
        show = QPushButton("Mostrar")
        show.setCheckable(True)
        show.toggled.connect(
            lambda on: self.key_edit.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password)
        )
        key_row.addWidget(self.key_edit, 1)
        key_row.addWidget(show)
        layout.addLayout(key_row)
        layout.addWidget(self._link(
            f'¿No tienes? <a href="{API_KEY_URL}">Crea una gratis en Google AI Studio</a>. '
            "Se guarda en el Administrador de credenciales de Windows, no en un archivo."
        ))

        layout.addWidget(self._label("Modelo"))
        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)
        for model, description in SUGGESTED_MODELS:
            self.model_combo.addItem(f"{model}  —  {description}", model)
        current = settings.ai_model or DEFAULT_MODEL
        index = self.model_combo.findData(current)
        if index >= 0:
            self.model_combo.setCurrentIndex(index)
        else:
            self.model_combo.setEditText(current)
        layout.addWidget(self.model_combo)
        layout.addWidget(self._link(
            f'Límites gratuitos de tu cuenta: <a href="{RATE_LIMITS_URL}">AI Studio → Rate limit</a>. '
            "Cada análisis gasta normalmente una sola petición."
        ))

        privacy = QLabel(PRIVACY_TEXT)
        privacy.setObjectName("Notice")
        privacy.setWordWrap(True)
        layout.addSpacing(4)
        layout.addWidget(privacy)

        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        buttons = QHBoxLayout()
        self.delete_button = QPushButton("Borrar clave")
        self.delete_button.setObjectName("Danger")
        self.delete_button.setEnabled(bool(stored))
        self.delete_button.clicked.connect(self._delete)
        self.test_button = QPushButton("Probar conexión")
        self.test_button.clicked.connect(self._test)
        cancel = QPushButton("Cancelar")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Guardar")
        save.setObjectName("Primary")
        save.clicked.connect(self._save)
        buttons.addWidget(self.delete_button)
        buttons.addStretch()
        buttons.addWidget(self.test_button)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        layout.addLayout(buttons)
        layout.setSizeConstraint(QVBoxLayout.SetMinimumSize)  # word-wrapped labels never get cut

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _label(text: str) -> QLabel:
        label = QLabel(text)
        label.setStyleSheet("font-weight: 600; margin-top: 6px;")
        return label

    @staticmethod
    def _link(html: str) -> QLabel:
        label = QLabel(html)
        label.setObjectName("Muted")
        label.setWordWrap(True)
        label.setOpenExternalLinks(True)
        label.setTextInteractionFlags(Qt.TextBrowserInteraction)
        return label

    def model(self) -> str:
        data = self.model_combo.currentData()
        text = self.model_combo.currentText().strip()
        if data and text.startswith(data):
            return data
        return text.split()[0] if text else DEFAULT_MODEL

    def _key(self) -> str:
        return self.key_edit.text().strip() or get_api_key()

    def _show(self, text: str, ok: bool) -> None:
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {COLORS['green'] if ok else COLORS['red']};")

    # ---------------------------------------------------------------- actions
    def _test(self) -> None:
        key, model = self._key(), self.model()
        self.test_button.setEnabled(False)
        self._show("Comprobando…", True)

        def work() -> None:
            GeminiProvider(key, model).check()

        def done(_result) -> None:
            self.test_button.setEnabled(True)
            self._show(f"✓ Conectado. El modelo {model} está disponible.", True)

        def failed(message: str) -> None:
            self.test_button.setEnabled(True)
            self._show(f"✗ {message}", False)

        self.tasks.run(work, done, failed)

    def _save(self) -> None:
        typed = self.key_edit.text().strip()
        if typed:
            # The key format has changed over time, so only obvious mistakes are
            # rejected here; "Probar conexión" is the real check.
            if len(typed) < 20 or any(ch.isspace() for ch in typed):
                self._show("✗ Eso no parece una clave de API completa. Cópiala otra vez de AI Studio.", False)
                return
            try:
                set_api_key(typed)
            except Exception as exc:  # keyring backend problems
                self._show(f"✗ No se ha podido guardar la clave: {exc}", False)
                return
        self.settings.ai_model = self.model()
        self.accept()

    def _delete(self) -> None:
        try:
            delete_api_key()
        except Exception as exc:
            self._show(f"✗ No se ha podido borrar: {exc}", False)
            return
        self.key_edit.clear()
        self.key_edit.setPlaceholderText("Pega aquí tu clave de Google AI Studio")
        self.delete_button.setEnabled(False)
        self._show("Clave borrada.", True)

