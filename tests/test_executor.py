from organizador.core.executor import apply_plan, undo
from organizador.core.history import last_undoable
from organizador.core.scanner import scan
from organizador.strategies.by_extension import ExtensionStrategy


def make_plan(root):
    return ExtensionStrategy().plan(root, scan(root).files)


def tree(root):
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())


def test_apply_moves_files_and_writes_journal(make_files, history_dir):
    root = make_files("foto.jpg", "apuntes.pdf")
    result = apply_plan(make_plan(root), history_dir)

    assert result.ok and len(result.done) == 2
    assert tree(root) == ["Documentos/apuntes.pdf", "Imágenes/foto.jpg"]
    assert result.journal.path.exists()
    assert len(result.journal.moves) == 2


def test_unselected_moves_are_not_applied(make_files, history_dir):
    root = make_files("foto.jpg", "apuntes.pdf")
    plan = make_plan(root)
    for move in plan.moves:
        move.selected = move.source.name == "foto.jpg"
    apply_plan(plan, history_dir)
    assert tree(root) == ["Imágenes/foto.jpg", "apuntes.pdf"]


def test_never_overwrites_a_file_that_appeared_after_planning(make_files, history_dir):
    root = make_files("foto.jpg")
    plan = make_plan(root)
    make_files("Imágenes/foto.jpg", root=root)  # appears between plan and apply

    result = apply_plan(plan, history_dir)
    assert result.ok
    assert tree(root) == ["Imágenes/foto (1).jpg", "Imágenes/foto.jpg"]


def test_missing_file_fails_but_others_continue(make_files, history_dir):
    root = make_files("foto.jpg", "apuntes.pdf")
    plan = make_plan(root)
    (root / "foto.jpg").unlink()

    result = apply_plan(plan, history_dir)
    assert len(result.done) == 1 and len(result.failed) == 1


def test_undo_restores_everything_and_removes_created_folders(make_files, history_dir):
    root = make_files("foto.jpg", "apuntes.pdf", "Imágenes/ya_estaba.png")
    before = tree(root)
    apply_plan(make_plan(root), history_dir)

    journal = last_undoable(history_dir)
    result = undo(journal)

    assert result.ok and result.restored == 2
    assert tree(root) == before
    assert not (root / "Documentos").exists()  # created by us -> removed
    assert (root / "Imágenes").exists()  # existed before -> kept
    assert last_undoable(history_dir) is None  # cannot be undone twice


def test_undo_keeps_folders_the_user_added_files_to(make_files, history_dir):
    root = make_files("apuntes.pdf")
    apply_plan(make_plan(root), history_dir)
    make_files("Documentos/nuevo.docx", root=root)

    undo(last_undoable(history_dir))
    assert tree(root) == ["Documentos/nuevo.docx", "apuntes.pdf"]
