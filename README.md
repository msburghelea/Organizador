# Organizador

Ordena el escritorio, la carpeta de descargas o cualquier carpeta de Windows en segundos, **revisando cada cambio antes de aplicarlo**, como en una pull request.

Dos modos:

- **Automático**: agrupa los archivos por tipo (Imágenes, Documentos, Vídeos...) con reglas que puedes editar.
- **Con IA** *(en desarrollo)*: le describes cómo lo quieres ("separa lo de clase por asignatura") y la IA propone una organización.

## Cómo funciona

```
Elegir carpeta → Escanear → Estrategia (reglas | IA) → PLAN → Revisar → Aplicar → Deshacer
```

Las estrategias **nunca tocan el disco**. Solo generan un *plan* (una lista de movimientos propuestos) que el usuario revisa y acepta. Así el modo IA es seguro: la IA propone y el programa valida y ejecuta.

### Seguridad

- Nunca borra ni sobrescribe nada. Si ya existe un archivo con el mismo nombre, se renombra (`foto (1).jpg`).
- Todo se puede **deshacer**. Cada operación se guarda en un historial que se actualiza tras cada movimiento, así que sigue siendo fiable aunque el programa se cierre a mitad.
- Valida cada destino: nada fuera de la carpeta elegida, nada de `../` ni de nombres reservados de Windows (`CON`, `NUL`...).
- Ignora los archivos ocultos o de sistema, los accesos directos, los archivos temporales de Office y las descargas en curso.
- Detecta la ubicación real del Escritorio aunque esté redirigido a OneDrive.

## Uso (versión de línea de comandos)

```bash
pip install -e .

organizador escritorio                 # vista previa, no cambia nada
organizador descargas --aplicar        # aplica tras pedir confirmación
organizador "D:\Fotos" --dejar-otros   # no mueve los archivos sin categoría
organizador --deshacer                 # deshace la última organización
```

Con `--reglas mis_reglas.json` puedes usar tus propias categorías ([ejemplo](src/organizador/data/default_rules.json)).

## Estructura

```
src/organizador/
├── core/            # lógica sin interfaz
│   ├── models.py      FileInfo, Move, Plan
│   ├── scanner.py     encuentra los archivos que se pueden organizar
│   ├── planner.py     convierte "archivo → carpeta" en rutas seguras
│   ├── validation.py  comprobaciones de seguridad
│   ├── executor.py    aplica y deshace los planes
│   ├── history.py     historial para deshacer
│   └── paths.py       carpetas especiales de Windows
├── strategies/      # deciden a dónde va cada archivo
│   └── by_extension.py
└── cli.py
```

## Desarrollo

```bash
pip install -e ".[dev]"
pytest
```

## Hoja de ruta

- [x] Núcleo: escaneo, plan, reglas por extensión, ejecución segura y deshacer
- [ ] Interfaz gráfica con revisión de cambios estilo GitHub
- [ ] Modo IA con Gemini
- [ ] Ejecutable `.exe` y release
