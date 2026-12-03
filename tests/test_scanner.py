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
