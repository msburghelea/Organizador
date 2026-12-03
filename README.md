# Organizador

Ordena el escritorio, la carpeta de descargas o cualquier carpeta de Windows en segundos, **revisando cada cambio antes de aplicarlo**, como en una pull request.

Dos modos:

- **Automático**: agrupa los archivos por tipo (Imágenes, Documentos, Vídeos...) con reglas que puedes editar. Los accesos directos los separa en **Juegos** y **Aplicaciones** leyendo a dónde apuntan (Steam, Epic, Riot, Rockstar...). Las carpetas las mira por dentro para proponer a dónde va cada una (una web o un proyecto a **Proyectos**, una carpeta de fotos a **Imágenes**), pero siempre las mueve enteras.
- **Con IA** *(en desarrollo)*: le describes cómo lo quieres ("separa lo de clase por asignatura") y la IA propone una organización.

![Pantalla de revisión](docs/captura.png)

## Cómo funciona

```
Elegir carpeta → Escanear → Estrategia (reglas | IA) → PLAN → Revisar → Aplicar → Deshacer
```

Las estrategias **nunca tocan el disco**. Solo generan un *plan* (una lista de movimientos propuestos) que el usuario revisa y acepta. Así el modo IA es seguro: la IA propone y el programa valida y ejecuta.

### Seguridad

- **Las carpetas no se abren nunca**: cada subcarpeta es una unidad. Así no se mezclan archivos de cosas distintas ni se rompen webs o proyectos (sus imágenes y su código siguen juntos).
- Nunca borra ni sobrescribe nada. Si ya existe un archivo con el mismo nombre, se renombra (`foto (1).jpg`).
- Todo se puede **deshacer**. Cada operación se guarda en un historial que se actualiza tras cada movimiento, así que sigue siendo fiable aunque el programa se cierre a mitad.
- Valida cada destino: nada fuera de la carpeta elegida, nada de `../` ni de nombres reservados de Windows (`CON`, `NUL`...).
- Ignora los archivos ocultos o de sistema, los accesos directos, los archivos temporales de Office y las descargas en curso.
- Detecta la ubicación real del Escritorio aunque esté redirigido a OneDrive, y avisa de los accesos directos del Escritorio público (de todos los usuarios), que Windows no deja mover sin permisos de administrador.

## Instalación y uso

Requiere Python 3.10 o superior.

```bash
git clone https://github.com/TU_USUARIO/organizador.git
cd organizador
pip install -e .
organizador
```

1. Elige una carpeta: Escritorio, Descargas, Documentos u otra cualquiera.
2. Elige el modo y pulsa **Analizar carpeta**.
3. Revisa los cambios propuestos. Puedes desmarcar lo que no quieras, mandar cualquier elemento a otra carpeta (clic derecho) o renombrar una carpeta de destino (doble clic), y recordar ese nombre para la próxima vez.
4. Pulsa **Aceptar cambios**. Si no te convence, **Deshacer** lo devuelve todo a su sitio.

### Línea de comandos

```bash
organizador-cli escritorio                 # vista previa, no cambia nada
organizador-cli descargas --aplicar        # aplica tras pedir confirmación
organizador-cli "D:\Fotos" --dejar-otros   # no mueve los archivos sin categoría
organizador-cli --deshacer                 # deshace la última organización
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
│   ├── shortcuts.py   lector de accesos directos .lnk y .url
│   ├── folders.py     decide a dónde va una carpeta mirando su contenido
│   ├── settings.py    preferencias guardadas (nombres de carpetas)
│   └── paths.py       carpetas especiales de Windows
├── strategies/      # deciden a dónde va cada archivo
│   └── by_extension.py
├── ui/              # interfaz gráfica (PySide6)
│   ├── main_window.py  barra lateral y pantallas
│   ├── review.py       revisión de cambios estilo pull request
│   ├── workers.py      tareas en segundo plano
│   └── theme.py        tema oscuro
└── cli.py
```

## Desarrollo

```bash
pip install -e ".[dev]"
pytest
```

## Hoja de ruta

- [x] Núcleo: escaneo, plan, reglas por extensión, ejecución segura y deshacer
- [x] Interfaz gráfica con revisión de cambios estilo GitHub
- [ ] Modo IA con Gemini
- [ ] Ejecutable `.exe` y release
