import struct

from organizador.core.scanner import scan
from organizador.core.shortcuts import read_lnk_file, classify_shortcut
from organizador.strategies.by_extension import ExtensionStrategy


def build_lnk(target: str, arguments: str = "", icon: str = "") -> bytes:
    """Build a minimal but valid .lnk file (MS-SHLLINK) pointing to ``target``."""
    flags = 0x02 | 0x80  # HasLinkInfo | IsUnicode
    if arguments:
        flags |= 0x20
    if icon:
        flags |= 0x40
    header = struct.pack("<I16sI", 0x4C, b"\x01\x14\x02\0\0\0\0\0\xc0\0\0\0\0\0\0F", flags)
    header += b"\0" * (0x4C - len(header))

    local_path = target.encode("latin-1") + b"\0"
    info_header_size = 0x1C
    volume_id = struct.pack("<IIII", 16, 3, 0, 16) + b"\0"
    volume_offset = info_header_size
    local_offset = volume_offset + len(volume_id)
    suffix_offset = local_offset + len(local_path)
    body = volume_id + local_path + b"\0"
    info_size = info_header_size + len(body)
    link_info = struct.pack(
        "<IIIIIII", info_size, info_header_size, 0x01, volume_offset, local_offset, 0, suffix_offset
    ) + body

    strings = b""
    for value in (arguments, icon):
        if value:
            strings += struct.pack("<H", len(value)) + value.encode("utf-16-le")
    return header + link_info + strings


def write(folder, name, content):
    path = folder / name
    path.write_bytes(content if isinstance(content, bytes) else content.encode())
    return path


def test_reads_lnk_target_and_arguments(tmp_path):
    lnk = write(tmp_path, "LoL.lnk", build_lnk(
        r"C:\Riot Games\Riot Client\RiotClientServices.exe", "--launch-product=league_of_legends"))
    info = read_lnk_file(lnk)
    assert info.target == r"C:\Riot Games\Riot Client\RiotClientServices.exe"
    assert info.arguments == "--launch-product=league_of_legends"


def test_classifies_games_apps_and_websites(tmp_path):
    cases = {
        "Fortnite.url": "[InternetShortcut]\nURL=com.epicgames.launcher://apps/fn?action=launch\n",
        "Persona 5.url": "[InternetShortcut]\nURL=steam://rungameid/1687950\nIconFile=C:\\Steam\\steam\\games\\p5.ico\n",
        "GitHub.url": "[InternetShortcut]\nURL=https://github.com\n",
        "Blender.url": "[InternetShortcut]\nURL=steam://rungameid/365670\n",
        "VALORANT.lnk": build_lnk(r"C:\Riot Games\Riot Client\RiotClientServices.exe"),
        "Roblox Player.lnk": build_lnk(r"C:\Users\x\AppData\Local\Roblox\Versions\v1\RobloxPlayerBeta.exe"),
        "Juego suelto.lnk": build_lnk(r"E:\Games\Hollow Knight\hollow_knight.exe"),
        "Visual Studio Code.lnk": build_lnk(r"C:\Users\x\AppData\Local\Programs\Microsoft VS Code\Code.exe"),
        "Roto.lnk": b"esto no es un acceso directo",
    }
    result = {name: classify_shortcut(write(tmp_path, name, data))[0] for name, data in cases.items()}
    assert result == {
        "Fortnite.url": "Juegos",
        "Persona 5.url": "Juegos",
        "GitHub.url": "Enlaces web",
        "Blender.url": "Aplicaciones",
        "VALORANT.lnk": "Juegos",
        "Roblox Player.lnk": "Juegos",
        "Juego suelto.lnk": "Juegos",
        "Visual Studio Code.lnk": "Aplicaciones",
        "Roto.lnk": "Aplicaciones",
    }


def test_reason_names_the_platform(tmp_path):
    path = write(tmp_path, "P5.url", "[InternetShortcut]\nURL=steam://rungameid/1\n")
    assert classify_shortcut(path) == ("Juegos", "juego (Steam)")


def test_strategy_sorts_shortcuts_only_when_included(make_files, tmp_path):
    root = make_files("cv.pdf")
    write(root, "Steam game.url", "[InternetShortcut]\nURL=steam://rungameid/1\n")
    write(root, "Blender.lnk", build_lnk(r"C:\Program Files\Blender Foundation\Blender\blender.exe"))

    without = ExtensionStrategy().plan(root, scan(root).files)
    assert [m.source.name for m in without.moves] == ["cv.pdf"]

    plan = ExtensionStrategy().plan(root, scan(root, include_shortcuts=True).files)
    dest = {m.source.name: m.destination.parent.name for m in plan.moves}
    assert dest == {"cv.pdf": "Documentos", "Steam game.url": "Juegos", "Blender.lnk": "Aplicaciones"}
