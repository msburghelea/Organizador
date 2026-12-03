"""AI mode tests with a fake provider: no network, no API key, no quota spent."""

import json

import pytest

from organizador.ai.base import AIError
from organizador.ai.gemini import GeminiProvider, RateLimited, translate_error
from organizador.core.scanner import scan
from organizador.strategies.ai import RESPONSE_SCHEMA, AIStrategy


class FakeProvider:
    name = "Gemini"
    model = "fake"

    def __init__(self, *answers):
        self.answers = list(answers)
        self.prompts = []

    def complete_json(self, system, prompt, schema):
        self.prompts.append(prompt)
        answer = self.answers.pop(0)
        return answer(prompt) if callable(answer) else answer

    def check(self):
        pass


def items_in(prompt):
    return [json.loads(line) for line in prompt.splitlines() if line.startswith("{")]


def by_name(plan, root):
    return {m.source.name: m.destination.parent.relative_to(root).as_posix() for m in plan.moves}


def test_follows_the_ai_answer(make_files):
    root = make_files("Tema 3 - Redes.pdf", "practica_bbdd.sql", "foto.jpg", "web/index.html")
    scanned = scan(root)
    items = scanned.files + scanned.folders

    def answer(prompt):
        names = {i["nombre"]: i["id"] for i in items_in(prompt)}
        return {"asignaciones": [
            {"id": names["Tema 3 - Redes.pdf"], "carpeta": "Clase/Redes", "motivo": "apuntes de redes"},
            {"id": names["practica_bbdd.sql"], "carpeta": "Clase/Bases de datos", "motivo": "práctica de BBDD"},
            {"id": names["foto.jpg"], "carpeta": "", "motivo": "no es de clase"},
            {"id": names["web"], "carpeta": "Proyectos", "motivo": "una web"},
        ]}

    provider = FakeProvider(answer)
    plan = AIStrategy(provider, "Separa lo de clase por asignatura").plan(root, items)

    assert by_name(plan, root) == {
        "Tema 3 - Redes.pdf": "Clase/Redes",
        "practica_bbdd.sql": "Clase/Bases de datos",
        "web": "Proyectos",
    }
    assert plan.unchanged == [root / "foto.jpg"]
    assert plan.strategy == "gemini"
    assert next(m for m in plan.moves if m.is_dir).source.name == "web"
    assert "Separa lo de clase por asignatura" in provider.prompts[0]


def test_only_metadata_is_sent(make_files):
    root = make_files("secreto.txt", "web/index.html", "web/logo.png")
    (root / "secreto.txt").write_text("CONTRASEÑA=1234", encoding="utf-8")
    scanned = scan(root)
    provider = FakeProvider({"asignaciones": []})
    AIStrategy(provider, "").plan(root, scanned.files + scanned.folders)

    prompt = provider.prompts[0]
    assert "CONTRASEÑA" not in prompt and str(root.parent) not in prompt
    sent = {i["nombre"]: i for i in items_in(prompt)}
    assert sent["web"]["contenido"] == "proyecto de código (web)"
    assert set(sent["secreto.txt"]) == {"id", "nombre", "tipo", "tamaño", "modificado"}


def test_bad_answers_never_reach_the_disk(make_files):
    root = make_files("a.txt", "b.txt", "c.txt", "d.txt", "e.txt", "web/index.html")
    scanned = scan(root)
    items = scanned.files + scanned.folders
    answer = {"asignaciones": [
        {"id": 0, "carpeta": "../../Windows", "motivo": "ataque"},
        {"id": 1, "carpeta": "C:/Windows/System32", "motivo": "ataque"},
        {"id": 2, "carpeta": "CON", "motivo": "nombre reservado"},
        {"id": 3, "carpeta": "Docs\\\\Varios//", "motivo": "barras raras"},
        {"id": 5, "carpeta": "web/dentro", "motivo": "dentro de sí misma"},
        {"id": 99, "carpeta": "X", "motivo": "id inventado"},
        "esto no es un objeto",
    ]}
    plan = AIStrategy(FakeProvider(answer), "").plan(root, items)

    assert by_name(plan, root) == {"d.txt": "Docs/Varios"}  # cleaned up and accepted
    reasons = plan.unchanged_reasons
    assert reasons[root / "a.txt"].startswith("destino no válido")
    assert reasons[root / "c.txt"].startswith("destino no válido")
    assert reasons[root / "e.txt"] == "Gemini no lo ha clasificado"
    assert reasons[root / "web"] == "una carpeta no puede ir dentro de sí misma"


def test_malformed_response_is_an_error(make_files):
    root = make_files("a.txt")
    with pytest.raises(AIError):
        AIStrategy(FakeProvider({"otra_cosa": 1}), "").plan(root, scan(root).files)


def test_batches_share_folder_names(make_files):
    root = make_files(*[f"f{i}.txt" for i in range(5)])

    def answer(prompt):
        return {"asignaciones": [{"id": i["id"], "carpeta": "Textos", "motivo": "texto"} for i in items_in(prompt)]}

    provider = FakeProvider(answer, answer, answer)
    plan = AIStrategy(provider, "", batch_size=2).plan(root, scan(root).files)

    assert len(provider.prompts) == 3
    assert "Textos" in provider.prompts[1]  # later batches know the folders already used
    assert len(plan.moves) == 5 and {m.destination.parent.name for m in plan.moves} == {"Textos"}


def test_schema_requires_every_field():
    item = RESPONSE_SCHEMA["properties"]["asignaciones"]["items"]
    assert set(item["required"]) == {"id", "carpeta", "motivo"}


# ------------------------------------------------------------ Gemini errors
class FakeAPIError(Exception):
    def __init__(self, code, message, details=""):
        super().__init__(message)
        self.code, self.message, self.details = code, message, details


@pytest.mark.parametrize("error, expected", [
    (FakeAPIError(400, "API key not valid. Please pass a valid API key."), "clave de API no es válida"),
    (FakeAPIError(404, "models/x is not found"), "no existe"),
    (FakeAPIError(429, "Quota exceeded", "quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier"), "de hoy"),
    (FakeAPIError(429, "Quota exceeded", "limit: 0, model: gemini-4"), "plan gratuito"),
    (FakeAPIError(503, "The model is overloaded. Please try again later."), "error 503: The model is overloaded"),
    (ConnectionError("connection refused"), "conexión"),
])
def test_errors_are_explained(error, expected):
    assert expected in str(translate_error(error, "x"))


def test_per_minute_limit_is_retried(monkeypatch):
    monkeypatch.setattr("organizador.ai.gemini.time.sleep", lambda _s: None)
    error = translate_error(FakeAPIError(429, "Quota exceeded", "'retryDelay': '7s'"), "x")
    assert isinstance(error, RateLimited) and error.retry_after == 8

    calls = []

    class Models:
        def get(self, model):
            calls.append(model)
            if len(calls) < 2:
                raise FakeAPIError(429, "Quota exceeded per minute", "'retryDelay': '3s'")
            return object()

    class Client:
        models = Models()

    GeminiProvider("key", "m", client=Client()).check()
    assert len(calls) == 2


def test_missing_key_is_a_clear_error():
    with pytest.raises(AIError, match="Falta la clave"):
        GeminiProvider("")


def test_nothing_goes_inside_a_project(make_files):
    """Real case: Gemini put loose code inside the user's projects."""
    root = make_files(
        "script_backup.py", "config.json", "foto.jpg",
        "api-tareas/package.json", "web-portfolio/index.html", "Cosas varias/notas.txt",
    )
    scanned = scan(root)
    items = scanned.files + scanned.folders

    def answer(prompt):
        ids = {i["nombre"]: i["id"] for i in items_in(prompt)}
        return {"asignaciones": [
            {"id": ids["script_backup.py"], "carpeta": "api-tareas", "motivo": "código"},
            {"id": ids["config.json"], "carpeta": "web-portfolio/config", "motivo": "configuración"},
            {"id": ids["foto.jpg"], "carpeta": "Cosas varias", "motivo": "foto"},
            {"id": ids["api-tareas"], "carpeta": "Proyectos", "motivo": "proyecto"},
        ]}

    provider = FakeProvider(answer)
    existing = [f.name for f in scanned.folders]
    plan = AIStrategy(provider, "", existing_folders=existing).plan(root, items)

    assert by_name(plan, root) == {"foto.jpg": "Cosas varias", "api-tareas": "Proyectos"}
    reasons = plan.unchanged_reasons
    assert reasons[root / "script_backup.py"] == "no se mete nada dentro del proyecto «api-tareas»"
    assert reasons[root / "config.json"] == "no se mete nada dentro del proyecto «web-portfolio»"
    # Gemini is told which existing folders are projects
    assert "api-tareas (proyecto: no meter nada dentro)" in provider.prompts[0]
    assert "Cosas varias (proyecto" not in provider.prompts[0]


def test_gemini_is_told_to_do_only_what_was_asked(make_files):
    root = make_files("a.jpg")
    provider = FakeProvider({"asignaciones": []})
    AIStrategy(provider, "ordena las imágenes por año").plan(root, scan(root).files)
    from organizador.strategies.ai import SYSTEM_PROMPT

    assert "Haz SOLO lo que piden" in SYSTEM_PROMPT
    assert "ordena las imágenes por año" in provider.prompts[0]


def test_server_errors_are_retried_then_explained(monkeypatch):
    monkeypatch.setattr("organizador.ai.gemini.time.sleep", lambda _s: None)
    calls = []

    class Models:
        def generate_content(self, **_kwargs):
            calls.append(1)
            if len(calls) < 3:
                raise FakeAPIError(503, "The model is overloaded.")
            return type("R", (), {"text": '{"asignaciones": []}'})()

    class Client:
        models = Models()

    provider = GeminiProvider("key", "m", client=Client())
    assert provider.complete_json("s", "p", {"type": "object"}) == {"asignaciones": []}
    assert len(calls) == 3  # two 503s, then it worked

    calls.clear()
    Models.generate_content = lambda self, **_k: (_ for _ in ()).throw(FakeAPIError(500, "Internal error"))
    with pytest.raises(AIError, match="error 500: Internal error"):
        provider.complete_json("s", "p", {"type": "object"})
