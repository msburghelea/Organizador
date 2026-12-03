"""Read Windows shortcuts (.lnk and .url) to find out what they open.

A shortcut's name says little ("Fortnite", "Blitz"), but its target does:
``steam://rungameid/...``, ``C:\\Riot Games\\...``, ``...\\Microsoft VS Code\\Code.exe``.
The .lnk reader follows Microsoft's [MS-SHLLINK] format and only reads the
parts we need, so no extra dependency (like pywin32) is required.
"""

from __future__ import annotations

import configparser
import re
import struct
from dataclasses import dataclass
from pathlib import Path

GAMES_FOLDER = "Juegos"
APPS_FOLDER = "Aplicaciones"
WEB_FOLDER = "Enlaces web"

# Launchers and stores: their own shortcuts and the games they install.
_GAME_MARKERS = {
    "steam://": "Steam",
    "\\steamapps\\": "Steam",
    "\\steam\\steam.exe": "Steam",
    "\\steam\\games\\": "Steam",
    "com.epicgames.launcher://": "Epic Games",
    "\\epic games\\": "Epic Games",
    "\\riot games\\": "Riot Games",
    "riotclient": "Riot Games",
    "\\rockstar games\\": "Rockstar",
    "\\roblox\\": "Roblox",
    "roblox-player": "Roblox",
    "\\gog galaxy\\": "GOG",
    "\\gog games\\": "GOG",
    "uplay://": "Ubisoft",
    "\\ubisoft\\": "Ubisoft",
    "origin2://": "EA",
    "\\ea games\\": "EA",
    "\\electronic arts\\": "EA",
    "battlenet://": "Battle.net",
    "\\battle.net\\": "Battle.net",
    "\\xboxgames\\": "Xbox",
    "\\curseforge": "CurseForge",
    "minecraft": "Minecraft",
    "\\games\\": "",
    "\\juegos\\": "",
}

# Steam also sells software. Its shortcuts look exactly like a game's
# (steam://rungameid/<id>), so well-known tools are listed by their app id.
STEAM_SOFTWARE_IDS = {
    "365670",   # Blender
    "1905180",  # OBS Studio
    "431960",   # Wallpaper Engine
    "431730",   # Aseprite
    "993090",   # Lossless Scaling
    "1840",     # Source Filmmaker
    "250820",   # SteamVR
}


@dataclass(frozen=True)
class ShortcutTarget:
    target: str = ""
    arguments: str = ""
    working_dir: str = ""
    icon: str = ""

    def text(self) -> str:
        """Everything we know about the target, for keyword matching."""
        return " ".join((self.target, self.arguments, self.working_dir, self.icon)).lower()


# --------------------------------------------------------------------- .url
def read_url_file(path: Path) -> ShortcutTarget:
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read_string(path.read_text(encoding="utf-8", errors="replace"))
    except (configparser.Error, OSError):
        return ShortcutTarget()
    section = parser["InternetShortcut"] if parser.has_section("InternetShortcut") else {}
    return ShortcutTarget(target=section.get("URL", ""), icon=section.get("IconFile", ""))


# --------------------------------------------------------------------- .lnk
_HAS_ID_LIST, _HAS_LINK_INFO = 0x01, 0x02
_STRING_FLAGS = (0x04, 0x08, 0x10, 0x20, 0x40)  # name, relative path, working dir, arguments, icon
_IS_UNICODE = 0x80


def _c_string(data: bytes, start: int, unicode: bool) -> str:
    if unicode:
        end = start
        while end + 1 < len(data) and data[end:end + 2] != b"\0\0":
            end += 2
        return data[start:end].decode("utf-16-le", errors="replace")
    end = data.find(b"\0", start)
    return data[start:end if end != -1 else len(data)].decode("mbcs" if _has_mbcs() else "latin-1", errors="replace")


def _has_mbcs() -> bool:
    try:
        "".encode("mbcs")
        return True
    except LookupError:
        return False


def read_lnk_file(path: Path) -> ShortcutTarget:
    try:
        data = path.read_bytes()
    except OSError:
        return ShortcutTarget()
    if len(data) < 0x4C or struct.unpack_from("<I", data, 0)[0] != 0x4C:
        return ShortcutTarget()

    try:
        flags = struct.unpack_from("<I", data, 0x14)[0]
        pos = 0x4C
        if flags & _HAS_ID_LIST:
            pos += 2 + struct.unpack_from("<H", data, pos)[0]

        target = ""
        if flags & _HAS_LINK_INFO:
            info_size, header_size, info_flags = struct.unpack_from("<III", data, pos)
            local_offset, _, suffix_offset = struct.unpack_from("<III", data, pos + 16)
            if info_flags & 0x01:  # VolumeIDAndLocalBasePath
                if header_size >= 0x24:
                    unicode_offset = struct.unpack_from("<I", data, pos + 28)[0]
                    target = _c_string(data, pos + unicode_offset, unicode=True)
                else:
                    target = _c_string(data, pos + local_offset, unicode=False)
                    suffix = _c_string(data, pos + suffix_offset, unicode=False)
                    target += suffix
            pos += info_size

        unicode = bool(flags & _IS_UNICODE)
        strings: list[str] = []
        for flag in _STRING_FLAGS:
            if not flags & flag:
                strings.append("")
                continue
            count = struct.unpack_from("<H", data, pos)[0]
            pos += 2
            size = count * 2 if unicode else count
            raw = data[pos:pos + size]
            strings.append(raw.decode("utf-16-le" if unicode else "latin-1", errors="replace"))
            pos += size
    except struct.error:
        return ShortcutTarget()  # truncated or unusual file: classify as a plain app

    _, relative, working_dir, arguments, icon = strings
    return ShortcutTarget(target=target or relative, arguments=arguments, working_dir=working_dir, icon=icon)


# ----------------------------------------------------------------- classify
def read_shortcut(path: Path) -> ShortcutTarget:
    suffix = path.suffix.lower()
    if suffix == ".url":
        return read_url_file(path)
    if suffix == ".lnk":
        return read_lnk_file(path)
    return ShortcutTarget()


def classify_shortcut(path: Path) -> tuple[str, str]:
    """Return ``(folder, reason)`` for a shortcut file."""
    info = read_shortcut(path)
    text = info.text()
    steam_id = re.search(r"steam://rungameid/(\d+)", text)
    if steam_id and steam_id.group(1) in STEAM_SOFTWARE_IDS:
        return APPS_FOLDER, "aplicación (Steam)"
    as_paths = text.replace("/", "\\")  # so "C:/Games/x" also matches "\\games\\"
    for marker, platform in _GAME_MARKERS.items():
        if marker in text or marker in as_paths:
            return GAMES_FOLDER, f"juego ({platform})" if platform else "juego"
    if info.target.lower().startswith(("http://", "https://")):
        return WEB_FOLDER, "enlace a una web"
    return APPS_FOLDER, "acceso directo a una aplicación"
