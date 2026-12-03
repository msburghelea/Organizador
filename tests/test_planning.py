from organizador.core.planner import Assignment, build_plan
from organizador.core.scanner import scan
from organizador.strategies.by_extension import ExtensionStrategy, load_rules


def plan_for(root, **kwargs):
    return ExtensionStrategy(**kwargs).plan(root, scan(root).files)


def test_default_rules_load():
    rules = load_rules()
    assert "jpg" in rules["Imágenes"]
    assert "pdf" in rules["Documentos"]


def test_groups_files_by_category(make_files):
    root = make_files("foto.jpg", "apuntes.pdf", "cancion.mp3")
    plan = plan_for(root)
    dest = {m.source.name: m.destination.relative_to(root).as_posix() for m in plan.moves}
    assert dest == {
        "foto.jpg": "Imágenes/foto.jpg",
        "apuntes.pdf": "Documentos/apuntes.pdf",
        "cancion.mp3": "Audio/cancion.mp3",
    }


def test_unknown_extension_goes_to_others_or_stays(make_files):
    root = make_files("raro.xyz")
    assert plan_for(root).moves[0].destination.parent.name == "Otros"
    plan = plan_for(root, move_unknown=False)
    assert plan.moves == [] and len(plan.unchanged) == 1


def test_name_conflict_with_existing_file_is_renamed(make_files):
    root = make_files("foto.jpg", "Imágenes/foto.jpg")
    move = plan_for(root).moves[0]
    assert move.destination.name == "foto (1).jpg"


def test_two_files_with_same_destination_get_unique_names(make_files, tmp_path):
    root = make_files("a/foto.jpg", "b/foto.jpg")
    files = scan(root, recursive=True).files
    plan = ExtensionStrategy().plan(root, files)
    assert sorted(m.destination.name for m in plan.moves) == ["foto (1).jpg", "foto.jpg"]


def test_file_already_in_place_is_not_moved(make_files):
    root = make_files("Imágenes/foto.jpg")
    plan = ExtensionStrategy().plan(root, scan(root, recursive=True).files)
    assert plan.moves == []


def test_invalid_folders_from_a_strategy_are_ignored(make_files):
    root = make_files("a.txt", "b.txt", "c.txt")
    files = scan(root).files
    bad = ["../fuera", "CON", "C:/Windows"]
    plan = build_plan(root, [Assignment(f, folder) for f, folder in zip(files, bad)], "test")
    assert plan.moves == []
    assert len(plan.unchanged) == 3
