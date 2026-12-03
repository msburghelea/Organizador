"""Create a messy "desktop" to try the organizer (and to record demos).

    python scripts/crear_demo.py                  # creates ./demo/Escritorio de prueba
    python scripts/crear_demo.py "D:\\Pruebas"     # or wherever you want

Only uses the standard library. PDFs, Word and Excel files, images and zips
are real files that open normally; audio and video files are placeholders
(only their names matter to the organizer).
"""

from __future__ import annotations

import json
import os
import struct
import sys
import time
import zipfile
import zlib
from pathlib import Path

# ----------------------------------------------------------------- formats


def pdf(title: str, body: str = "") -> bytes:
    """A one-page PDF with a title and a line of text."""
    def esc(text: str) -> str:
        return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    stream = f"BT /F1 20 Tf 60 770 Td ({esc(title)}) Tj ET\nBT /F1 12 Tf 60 740 Td ({esc(body)}) Tj ET"
    data = stream.encode("cp1252", errors="replace")
    objects = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
        b"<</Length %d>>stream\n" % len(data) + data + b"\nendstream",
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj" % number + obj + b"endobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)


def _zip(files: dict[str, str]) -> bytes:
    import io

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def _xml_escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def docx(*paragraphs: str) -> bytes:
    body = "".join(f"<w:p><w:r><w:t>{_xml_escape(p)}</w:t></w:r></w:p>" for p in paragraphs)
    return _zip({
        "[Content_Types].xml": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            "</Types>"
        ),
        "_rels/.rels": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            "</Relationships>"
        ),
        "word/document.xml": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            f"<w:body>{body}</w:body></w:document>"
        ),
    })


def xlsx(rows: list[list[str]]) -> bytes:
    def cell(ref: str, value: str) -> str:
        return f'<c r="{ref}" t="inlineStr"><is><t>{_xml_escape(value)}</t></is></c>'

    sheet = "".join(
        f'<row r="{r}">' + "".join(cell(f"{chr(65 + c)}{r}", v) for c, v in enumerate(row)) + "</row>"
        for r, row in enumerate(rows, start=1)
    )
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    return _zip({
        "[Content_Types].xml": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            "</Types>"
        ),
        "_rels/.rels": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'<Relationship Id="rId1" Type="{rel}/officeDocument" Target="xl/workbook.xml"/>'
            "</Relationships>"
        ),
        "xl/workbook.xml": (
            f'<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="{main}" xmlns:r="{rel}">'
            '<sheets><sheet name="Hoja1" sheetId="1" r:id="rId1"/></sheets></workbook>'
        ),
        "xl/_rels/workbook.xml.rels": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'<Relationship Id="rId1" Type="{rel}/worksheet" Target="worksheets/sheet1.xml"/>'
            "</Relationships>"
        ),
        "xl/worksheets/sheet1.xml": (
            f'<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="{main}"><sheetData>{sheet}</sheetData></worksheet>'
        ),
    })


def png(color: tuple[int, int, int], size: tuple[int, int] = (320, 200)) -> bytes:
    """A solid-colour PNG with a lighter band, so it is visibly an image."""
    width, height = size
    light = tuple(min(255, c + 60) for c in color)
    rows = b"".join(
        b"\x00" + bytes(light if height // 3 < y < height // 2 else color) * width for y in range(height)
    )

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def url(target: str) -> str:
    return f"[InternetShortcut]\nURL={target}\n"


PLACEHOLDER = b"Archivo de ejemplo creado por crear_demo.py\n"

# ------------------------------------------------------------------ content

LOOSE_FILES: dict[str, bytes | str] = {
    # Clase (varias asignaturas mezcladas)
    "Tema 1 - Introducción a Redes.pdf": pdf("Tema 1 - Introduccion a Redes", "Modelo OSI y TCP/IP"),
    "Tema 4 - Subnetting.pdf": pdf("Tema 4 - Subnetting", "Mascaras, CIDR y VLSM"),
    "Ejercicios subnetting resueltos.pdf": pdf("Ejercicios de subnetting", "Soluciones"),
    "Apuntes SO - Procesos e hilos.docx": docx("Sistemas Operativos", "Procesos, hilos y planificacion."),
    "Trabajo Sistemas - Comandos Linux.docx": docx("Trabajo de Sistemas", "Comandos basicos de Linux."),
    "Practica 3 BBDD - consultas.sql": "SELECT nombre, COUNT(*) FROM alumnos GROUP BY nombre;\n",
    "Normalización ejercicios.pdf": pdf("Bases de datos - Normalizacion", "1FN, 2FN y 3FN"),
    "Examen Programación junio 2025.pdf": pdf("Examen de Programacion", "Junio 2025"),
    "Ejercicio_bucles_java.java": "public class Bucles {\n    public static void main(String[] a) {}\n}\n",
    "horario 2º DAW.png": png((40, 90, 160)),
    "calendario exámenes.xlsx": xlsx([["Asignatura", "Fecha"], ["Redes", "12/01"], ["Sistemas", "15/01"], ["BBDD", "19/01"]]),
    # Trabajo
    "CV_2026.pdf": pdf("Curriculum Vitae", "Tecnico en sistemas y desarrollo"),
    "Carta de presentación - prácticas.docx": docx("Carta de presentacion", "Estimado equipo de seleccion:"),
    "oferta junior backend.txt": "Oferta: desarrollador/a junior backend. Requisitos: Python, SQL, Git.\n",
    # Personal y papeleo
    "factura luz noviembre.pdf": pdf("Factura electricidad", "Noviembre 2026"),
    "nómina octubre.pdf": pdf("Nomina", "Octubre 2026"),
    "contrato alquiler piso.pdf": pdf("Contrato de alquiler", "Vivienda habitual"),
    "gastos 2026.csv": "fecha;concepto;importe\n2026-11-01;Alquiler;550\n2026-11-03;Supermercado;62,40\n",
    "presupuesto viaje Japón.xlsx": xlsx([["Concepto", "Euros"], ["Vuelos", "900"], ["Hotel", "1100"], ["JR Pass", "350"]]),
    "entradas concierto.pdf": pdf("Entradas", "Concierto - Pista"),
    "receta lasaña.pdf": pdf("Lasana de la abuela", "Ingredientes y pasos"),
    "lista de la compra.txt": "- leche\n- huevos\n- tomate\n- pasta\n",
    "ideas para el TFG.md": "# Ideas TFG\n\n- Organizador de archivos con IA\n- App de horarios\n",
    # Fotos, capturas y multimedia
    "IMG_20250815_playa.jpg": png((30, 140, 200)),
    "IMG_20250816_cena.jpg": png((180, 90, 40)),
    "Captura de pantalla 2026-11-28 112233.png": png((60, 60, 70)),
    "Captura de pantalla 2026-12-01 094510.png": png((70, 60, 60)),
    "meme gato.png": png((200, 170, 60)),
    "logo_portfolio.svg": '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64"><circle cx="32" cy="32" r="28" fill="#2f81f7"/></svg>\n',
    "vlog vacaciones.mp4": PLACEHOLDER,
    "nota de voz 12.m4a": PLACEHOLDER,
    "canción ensayo.mp3": PLACEHOLDER,
    # Código suelto y descargas
    "script_backup.py": "import shutil\n\nshutil.make_archive('copia', 'zip', 'Documentos')\n",
    "notas git.md": "# Git\n\n- git switch -c rama\n- git rebase -i HEAD~3\n",
    "config.json": json.dumps({"tema": "oscuro", "idioma": "es"}, indent=2),
    "proyecto_final_entrega.zip": _zip({"LEEME.txt": "Entrega del proyecto final\n"}),
    "fuentes Roboto.zip": _zip({"OFL.txt": "SIL Open Font License\n"}),
    # Accesos directos a juegos y webs
    "Hollow Knight.url": url("steam://rungameid/367520"),
    "Fortnite.url": url("com.epicgames.launcher://apps/fn%3A4fe75bbc5a674f4f9b356b5c90567da5%3AFortnite?action=launch"),
    "Moodle del instituto.url": url("https://moodle.example.edu"),
    "GitHub.url": url("https://github.com"),
}

FOLDERS: dict[str, dict[str, bytes | str]] = {
    "web-portfolio": {
        "index.html": "<!doctype html><title>Portfolio</title><img src='img/foto.png'>\n",
        "style.css": "body { font-family: sans-serif; }\n",
        "img/foto.png": png((90, 160, 90)),
    },
    "api-tareas": {
        "package.json": json.dumps({"name": "api-tareas", "version": "1.0.0"}, indent=2),
        "src/index.js": "console.log('API de tareas');\n",
        "README.md": "# API de tareas\n",
    },
    "Fotos Roma 2025": {f"IMG_2025070{i}_roma.jpg": png((150 + i * 10, 100, 80)) for i in range(1, 8)},
    "Apuntes 1º curso": {
        "Fundamentos de hardware.pdf": pdf("Fundamentos de hardware"),
        "Lenguaje de marcas - XML.pdf": pdf("Lenguaje de marcas", "XML y DTD"),
        "FOL - tema 2.pdf": pdf("FOL", "Tema 2"),
    },
    "Cosas varias": {
        "presupuesto móvil.pdf": pdf("Presupuesto movil"),
        "wallpaper.png": png((20, 20, 40)),
        "notas.txt": "cosas que no se donde poner\n",
        "cancion.mp3": PLACEHOLDER,
    },
}


def create(target: Path) -> Path:
    root = target / "Escritorio de prueba"
    if root.exists() and any(root.iterdir()):
        raise SystemExit(f"Ya existe y no está vacía: {root}\nBórrala o elige otra carpeta.")
    root.mkdir(parents=True, exist_ok=True)

    now = time.time()
    entries = [(name, content) for name, content in LOOSE_FILES.items()]
    entries += [(f"{folder}/{name}", content) for folder, files in FOLDERS.items() for name, content in files.items()]
    for index, (relative, content) in enumerate(entries):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, str):
            path.write_text(content, encoding="utf-8")
        else:
            path.write_bytes(content)
        stamp = now - index * 86_400 * 3  # spread dates over the last months
        os.utime(path, (stamp, stamp))
    return root


def main() -> None:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.cwd() / "demo"
    root = create(target)
    files = sum(1 for p in root.rglob("*") if p.is_file())
    print(f"Creada: {root}\n{len(LOOSE_FILES)} archivos sueltos, {len(FOLDERS)} carpetas, {files} archivos en total.")
    print("Ábrela en el organizador con «Otra…».")


if __name__ == "__main__":
    main()
