from organizador.core.scanner import scan


def names(result):
    return [f.name for f in result.files]


def test_lists_loose_files_sorted(make_files):
    root = make_files("b.pdf", "A.jpg")
    assert names(scan(root)) == ["A.jpg", "b.pdf"]


def test_subfolders_are_units_and_never_opened(make_files):
    root = make_files(
        "suelto.jpg",
        "aplicacion1/index.html", "aplicacion1/logo.png",
        "aplicacion2/index.html", "aplicacion2/img/fondo.jpg",
    )
    result = scan(root)
    assert names(result) == ["suelto.jpg"]
    assert [p.name for p in result.folders] == ["aplicacion1", "aplicacion2"]


def test_skips_system_hidden_temp_and_shortcuts(make_files):
    root = make_files(
        "desktop.ini", ".oculto", "~$informe.docx", "video.mp4.crdownload", "Chrome.lnk", "foto.png"
    )
    result = scan(root)
    assert names(result) == ["foto.png"]
    assert len(result.skipped) == 5


def test_hidden_folders_are_not_listed(make_files):
    root = make_files(".git/HEAD", "visible/a.txt")
    assert [p.name for p in scan(root).folders] == ["visible"]


def test_shortcuts_can_be_included(make_files):
    root = make_files("Chrome.lnk")
    assert names(scan(root, include_shortcuts=True)) == ["Chrome.lnk"]


def test_extension_is_lowercase_without_dot(make_files):
    root = make_files("FOTO.JPG", "LEEME")
    exts = {f.name: f.extension for f in scan(root).files}
    assert exts == {"FOTO.JPG": "jpg", "LEEME": ""}


def test_file_limit(make_files):
    root = make_files(*[f"f{i:02}.txt" for i in range(30)])
    result = scan(root, max_files=10)
    assert len(result.files) == 10 and result.truncated


def test_symlinks_are_skipped(make_files):
    import os

    root = make_files("a.txt")
    try:
        os.symlink(root / "a.txt", root / "enlace.txt")
    except (OSError, NotImplementedError):
        return  # creating symlinks needs special rights on Windows
    assert names(scan(root)) == ["a.txt"]
