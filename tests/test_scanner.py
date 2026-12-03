from organizador.core.scanner import scan


def names(result):
    return [f.name for f in result.files]


def test_lists_top_level_files_sorted(make_files):
    root = make_files("b.pdf", "A.jpg", "sub/dentro.txt")
    assert names(scan(root)) == ["A.jpg", "b.pdf"]


def test_recursive_includes_subfolders(make_files):
    root = make_files("a.jpg", "sub/dentro.txt")
    assert sorted(names(scan(root, recursive=True))) == ["a.jpg", "dentro.txt"]


def test_skips_system_hidden_temp_and_shortcuts(make_files):
    root = make_files(
        "desktop.ini", ".oculto", "~$informe.docx", "video.mp4.crdownload", "Chrome.lnk", "foto.png"
    )
    result = scan(root)
    assert names(result) == ["foto.png"]
    assert len(result.skipped) == 5


def test_shortcuts_can_be_included(make_files):
    root = make_files("Chrome.lnk")
    assert names(scan(root, include_shortcuts=True)) == ["Chrome.lnk"]


def test_extension_is_lowercase_without_dot(make_files):
    root = make_files("FOTO.JPG", "LEEME")
    exts = {f.name: f.extension for f in scan(root).files}
    assert exts == {"FOTO.JPG": "jpg", "LEEME": ""}


def test_code_projects_are_protected(make_files):
    root = make_files(
        "foto.jpg",
        "projects/AreaRpg/package.json", "projects/AreaRpg/src/main.js",
        "projects/web/.git/HEAD", "projects/web/index.html",
        "projects/notas/ideas.txt",
    )
    result = scan(root, recursive=True)
    assert sorted(names(result)) == ["foto.jpg", "ideas.txt"]
    assert sorted(p.name for p in result.protected_dirs) == ["AreaRpg", "web"]


def test_generated_folders_are_never_entered(make_files):
    root = make_files("venv/lib/x.py", "node_modules/a/index.js", "__pycache__/m.pyc", "doc.pdf")
    assert names(scan(root, recursive=True)) == ["doc.pdf"]


def test_depth_and_file_limits(make_files):
    root = make_files("a/b/c/d/e/hondo.txt", "a/arriba.txt")
    result = scan(root, recursive=True, max_depth=3)
    assert names(result) == ["arriba.txt"] and result.truncated

    root = make_files(*[f"f{i}.txt" for i in range(30)], root=root.parent / "muchos")
    result = scan(root, max_files=10)
    assert len(result.files) == 10 and result.truncated


def test_big_project_tree_is_fast(make_files):
    import time

    files = [f"projects/app/node_modules/pkg{i}/f{j}.js" for i in range(200) for j in range(25)]
    root = make_files("projects/app/package.json", *files)
    start = time.perf_counter()
    result = scan(root, recursive=True)
    assert result.files == [] and time.perf_counter() - start < 0.5


def test_symlinked_folders_are_not_followed(make_files):
    import os

    root = make_files("real/a.txt")
    try:
        os.symlink(root, root / "bucle", target_is_directory=True)
    except (OSError, NotImplementedError):
        return  # creating symlinks needs special rights on Windows
    result = scan(root, recursive=True)
    assert names(result) == ["a.txt"]
