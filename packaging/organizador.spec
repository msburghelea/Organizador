# PyInstaller recipe for Organizador.exe — build with:
#     pyinstaller packaging/organizador.spec --noconfirm
# The result is a single file: dist/Organizador.exe

import os

SRC = os.path.join(SPECPATH, "..", "src")
DATA = os.path.join(SRC, "organizador", "data")

a = Analysis(
    [os.path.join(SPECPATH, "launcher.py")],
    pathex=[SRC],
    datas=[(os.path.join(DATA, pattern), "organizador/data") for pattern in ("*.json", "*.svg", "*.png", "*.ico")],
    hiddenimports=["keyring.backends.Windows"],
    excludes=["tkinter", "unittest", "pytest"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    name="Organizador",
    icon=os.path.join(DATA, "icon.ico"),
    console=False,  # a window app: no black console behind it
    upx=False,  # UPX-compressed executables are often flagged by antivirus software
)
