# Organizador

Ordena el escritorio, la carpeta de descargas o cualquier carpeta de Windows en segundos, **revisando cada cambio antes de aplicarlo**, como en una pull request.

Dos modos:

- **Automático**: agrupa los archivos por tipo (Imágenes, Documentos, Vídeos...) con reglas que puedes editar. Los accesos directos los separa en **Juegos** y **Aplicaciones** leyendo a dónde apuntan (Steam, Epic, Riot, Rockstar...). Las carpetas las mira por dentro para proponer a dónde va cada una (una web o un proyecto a **Proyectos**, una carpeta de fotos a **Imágenes**), pero siempre las mueve enteras.
- **Con IA (Gemini)**: le describes cómo lo quieres ("separa lo de clase por asignatura y los juegos por plataforma") y Gemini propone una organización, que revisas igual que en el modo automático.

![Pantalla de revisión](docs/captura.png)

## Cómo funciona

```
Elegir carpeta → Escanear → Estrategia (reglas | IA) → PLAN → Revisar → Aplicar → Deshacer
```

Las estrategias **nunca tocan el disco**. Solo generan un *plan* (una lista de movimientos propuestos) que el usuario revisa y acepta. Así el modo IA es seguro: la IA propone y el programa valida y ejecuta.

### Modo IA

- Solo se envían **metadatos**: nombres, tamaños, fechas, a dónde apuntan los accesos directos (sin tu ruta de usuario) y un resumen de cada carpeta. **Nunca el contenido de los archivos.**
- La respuesta se pide como **JSON con un esquema fijo** y se trata como datos no fiables: ids desconocidos se ignoran, y cada carpeta propuesta pasa la misma validación que el modo automático (nada de `../`, rutas absolutas ni nombres reservados).
- Pensado para el **plan gratuito**: un análisis es normalmente **una sola petición**, el modelo por defecto es `gemini-3.5-flash-lite` (el de más cuota gratuita), "Probar conexión" no gasta cuota de generación, y los límites por minuto se reintentan solos.
- La clave de API se guarda en el **Administrador de credenciales de Windows** (`keyring`), nunca en un archivo.
- Todo pasa por una interfaz `AIProvider` mínima: añadir otro proveedor (OpenAI, Ollama...) es escribir una clase.

### Seguridad

- **Las carpetas no se abren nunca**: cada subcarpeta es una unidad. Así no se mezclan archivos de cosas distintas ni se rompen webs o proyectos (sus imágenes y su código siguen juntos).
- Nunca borra ni sobrescribe nada. Si ya existe un archivo con el mismo nombre, se renombra (`foto (1).jpg`).
- Todo se puede **deshacer**. Cada operación se guarda en un historial que se actualiza tras cada movimiento, así que sigue siendo fiable aunque el programa se cierre a mitad.
- Valida cada destino: nada fuera de la carpeta elegida, nada de `../` ni de nombres reservados de Windows (`CON`, `NUL`...).
- Ignora los archivos ocultos o de sistema, los accesos directos, los archivos temporales de Office y las descargas en curso.
- Detecta la ubicación real del Escritorio aunque esté redirigido a OneDrive, y avisa de los accesos directos del Escritorio público (de todos los usuarios), que Windows no deja mover sin permisos de administrador.

## Instalación y uso

Requiere Python 3.10 o superior.

```powershell
git clone https://github.com/TU_USUARIO/organizador.git
cd organizador
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
organizador
```

Para el modo IA necesitas una clave gratuita de [Google AI Studio](https://aistudio.google.com/apikey); pégala en **Configurar IA**.

1. Elige una carpeta: Escritorio, Descargas, Documentos u otra cualquiera. Verás al momento lo que contiene.
2. Escribe cómo quieres ordenarla y pulsa **Ordenar con Gemini**, o pulsa **Ordenar por tipo** para usar las reglas automáticas (sin IA).
3. Revisa los cambios propuestos. Puedes desmarcar lo que no quieras, mandar cualquier elemento a otra carpeta (clic derecho) o renombrar una carpeta de destino (doble clic), y recordar ese nombre para la próxima vez.
4. Pulsa **Aceptar cambios**. Si no te convence, **Deshacer** lo devuelve todo a su sitio.

### Línea de comandos

```bash
organizador-cli escritorio                 # vista previa, no cambia nada
organizador-cli descargas --aplicar        # aplica tras pedir confirmación
organizador-cli "D:\Fotos" --dejar-otros   # no mueve los archivos sin categoría
organizador-cli --deshacer                 # deshace la última organización
organizador-cli escritorio --accesos --carpetas --ia "juegos por plataforma"   # con Gemini
```

Con `--reglas mis_reglas.json` puedes usar tus propias categorías ([ejemplo](src/organizador/data/default_rules.json)).

### Carpeta de prueba

```bash
python scripts/crear_demo.py      # crea demo/Escritorio de prueba con ~60 archivos desordenados
```

Apuntes de varias asignaturas, CV, facturas, fotos, capturas, código, una web, un proyecto y accesos directos a juegos: ideal para comparar el modo automático con el de IA.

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
│   ├── by_extension.py  reglas por tipo
│   └── ai.py            Gemini: prompt, esquema JSON, lotes y validación
├── ai/              # proveedores de IA
│   ├── base.py          interfaz AIProvider
│   ├── gemini.py        Gemini (google-genai) y errores traducidos
│   └── secrets.py       clave en el Administrador de credenciales
├── ui/              # interfaz gráfica (PySide6)
│   ├── main_window.py  ventana y flujo entre pantallas
│   ├── overview.py     contenido de la carpeta e instrucciones
│   ├── review.py       revisión de cambios estilo pull request
│   ├── ai_dialog.py    ajustes de Gemini
│   ├── workers.py      tareas en segundo plano
│   └── theme.py        tema oscuro
└── cli.py
```

## Desarrollo

```bash
pip install -e ".[dev]"
pytest            # los tests de IA usan un proveedor falso: no gastan cuota
```

## Hoja de ruta

- [x] Núcleo: escaneo, plan, reglas por extensión, ejecución segura y deshacer
- [x] Interfaz gráfica con revisión de cambios estilo GitHub
- [x] Modo IA con Gemini
- [ ] Ejecutable `.exe` y release
