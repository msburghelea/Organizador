<p align="center">
  <img src="src/organizador/data/icon.png" width="96" alt="Icono de Organizador">
</p>

<h1 align="center">Organizador</h1>

<p align="center">
  Ordena el escritorio o cualquier carpeta de Windows por tipo de archivo o pidiéndoselo a Gemini,<br>
  <b>revisando cada cambio antes de aplicarlo</b>, como en una pull request.
</p>

<p align="center">
  <a href="https://github.com/msburghelea/Organizador/actions/workflows/tests.yml"><img src="https://github.com/msburghelea/Organizador/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="https://github.com/msburghelea/Organizador/releases/latest"><img src="https://img.shields.io/github/v/release/msburghelea/Organizador" alt="Última versión"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-blue" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/plataforma-Windows-0078d4" alt="Windows">
  <a href="LICENSE"><img src="https://img.shields.io/badge/licencia-MIT-green" alt="Licencia MIT"></a>
</p>

<p align="center">
  <img src="docs/demo-gemini.gif" width="880" alt="Demo real: se pide a Gemini «ordena las imágenes por año», propone 6 cambios, se revisan y se aplican">
  <br>
  <sub>Grabación real: «ordena las imágenes por año». Gemini propone 6 cambios, solo de imágenes, y nada se mueve hasta aceptarlos.</sub>
</p>

## Descarga

**[⬇ Descargar Organizador.exe](https://github.com/msburghelea/Organizador/releases/latest)**: un solo archivo, sin instalar nada.

> El `.exe` no está firmado digitalmente, así que Windows puede mostrar «Windows protegió su PC». Pulsa **Más información → Ejecutar de todas formas**. Lo compila GitHub Actions a partir de este código.

## Qué hace

1. **Eliges una carpeta** y ves al momento lo que contiene. Puedes navegar como en el Explorador: doble clic para entrar en una carpeta o abrir un archivo, y la ruta de arriba para volver.
2. **Dices cómo la quieres**:
   - **Por tipo** (sin IA): imágenes, documentos, vídeos… Los accesos directos se separan en **Juegos** y **Aplicaciones** leyendo a dónde apuntan (Steam, Epic, Riot, Rockstar…), y las carpetas se clasifican mirando su contenido.
   - **Con Gemini**, en tus palabras: *«separa lo de clase por asignatura y los juegos por plataforma»*, *«ordena las imágenes por año»*… Gemini hace solo lo que pides y deja el resto donde está.
3. **Revisas los cambios** como en GitHub: una casilla por archivo y por carpeta, clic derecho para mandar algo a otra carpeta y doble clic para renombrar un destino.
4. **Aceptas** y ves exactamente a dónde ha ido cada cosa. Si no te convence, **Deshacer** lo devuelve todo a su sitio.

| Contenido de la carpeta | Propuesta de Gemini, lista para revisar |
|---|---|
| ![Vista de la carpeta con la barra de instrucciones](docs/vista.png) | ![Revisión estilo pull request de una propuesta de Gemini](docs/revision-gemini.png) |

<details>
<summary>Ver también el modo <b>Ordenar por tipo</b> (sin IA)</summary>
<br>
<img src="docs/demo-tipo.gif" width="860" alt="Demo del modo por tipo: 45 cambios en 10 carpetas, desmarcar uno y aplicar">
</details>

## Cómo funciona

```mermaid
flowchart LR
    A[Carpeta] --> B[Escáner]
    B --> C{Estrategia}
    C -->|reglas| D[Por tipo]
    C -->|instrucciones| E[Gemini]
    D --> F[Plan]
    E -->|JSON validado| F
    F --> G[Revisión del usuario]
    G --> H[Ejecutor]
    H --> I[(Historial)]
    I -.-> J[Deshacer]
```

La idea central: **las estrategias nunca tocan el disco**. Solo proponen un *plan* (una lista de movimientos) que pasa por la validación y por tu revisión. Por eso el modo IA es seguro: la IA propone y el programa valida y ejecuta.

### Seguridad

- **Las carpetas no se abren nunca**: cada subcarpeta se mueve entera o se queda donde está. Así no se mezclan archivos de cosas distintas.
- **Los proyectos de código están protegidos**: nada puede ir *dentro* de una web, un repo git o un proyecto Node/Python…, ni aunque lo proponga la IA. Y una carpeta que es un proyecto no se puede reordenar por dentro.
- Nunca borra ni sobrescribe. Si un nombre ya existe, se guarda como `foto (1).jpg`.
- **Todo se puede deshacer**. El historial se actualiza tras cada movimiento, así que sigue siendo fiable aunque el programa se cierre a mitad.
- Cada destino se valida: nada fuera de la carpeta elegida, ni `../`, ni rutas absolutas, ni nombres reservados de Windows (`CON`, `NUL`…).
- Ignora los archivos ocultos o de sistema, los temporales de Office y las descargas en curso. Detecta el Escritorio real aunque esté en OneDrive.

### Modo IA

- Solo se envían **metadatos**: nombres, tamaños, fechas, a dónde apuntan los accesos directos (sin tu ruta de usuario) y un resumen de cada carpeta. **Nunca el contenido de los archivos.**
- La respuesta se pide como **JSON con un esquema fijo** y se trata como datos no fiables. Los ids desconocidos se ignoran, y cada carpeta propuesta pasa la misma validación que en el modo por tipo. Hay tests con una "IA maliciosa" que propone `../../Windows`, `C:/Windows/System32` o meter código dentro de un proyecto.
- Pensado para el **plan gratuito**: un análisis suele ser **una sola petición**, el modelo por defecto es `gemini-3.5-flash-lite`, «Probar conexión» no gasta cuota y los límites por minuto se reintentan solos.
- La clave de API se guarda en el **Administrador de credenciales de Windows** (`keyring`), nunca en un archivo.
- Una interfaz `AIProvider` mínima: añadir otro proveedor (OpenAI, Ollama…) es escribir una clase.

## Desde el código

Requiere Python 3.10 o superior.

```powershell
git clone https://github.com/msburghelea/Organizador.git
cd Organizador
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
organizador
```

Para el modo IA necesitas una clave gratuita de [Google AI Studio](https://aistudio.google.com/apikey); pégala en **Configurar IA**.

<details>
<summary>Línea de comandos y carpeta de prueba</summary>

```powershell
organizador-cli escritorio                 # vista previa, no cambia nada
organizador-cli descargas --aplicar        # aplica tras pedir confirmación
organizador-cli --deshacer                 # deshace la última organización
organizador-cli escritorio --accesos --carpetas --ia "juegos por plataforma"   # con Gemini

python scripts/crear_demo.py               # crea demo/Escritorio de prueba con ~60 archivos desordenados
```

Con `--reglas mis_reglas.json` puedes usar tus propias categorías ([ejemplo](src/organizador/data/default_rules.json)).
</details>

## Desarrollo

```powershell
pytest                       # 75 tests; los de IA usan un proveedor falso y no gastan cuota
.\scripts\build_exe.ps1      # compila dist\Organizador.exe y lo comprueba con --self-test
```

- **Integración continua**: cada push ejecuta los tests en Windows con Python 3.10 y 3.13.
- **Releases automáticas**: al subir una etiqueta (`git tag v1.2.0 && git push --tags`), GitHub Actions ejecuta los tests, compila el `.exe` con PyInstaller, comprueba que arranca y publica la Release.

<details>
<summary>Estructura del código</summary>

```
src/organizador/
├── core/              lógica sin interfaz
│   ├── models.py        FileInfo, Move, Plan
│   ├── scanner.py       qué se puede ordenar
│   ├── planner.py       "archivo → carpeta" a rutas seguras; editar el plan
│   ├── validation.py    comprobaciones de seguridad (rutas, nombres, proyectos)
│   ├── executor.py      aplica y deshace los planes
│   ├── history.py       historial para deshacer
│   ├── shortcuts.py     lector de accesos directos .lnk (formato MS-SHLLINK) y .url
│   ├── folders.py       a dónde va una carpeta según su contenido; detección de proyectos
│   ├── settings.py      preferencias (nombres de carpetas, modelo…)
│   └── paths.py         carpetas especiales de Windows
├── strategies/        deciden a dónde va cada elemento
│   ├── by_extension.py  reglas por tipo
│   └── ai.py            Gemini: prompt, esquema JSON, lotes y validación
├── ai/                proveedores de IA
│   ├── base.py          interfaz AIProvider
│   ├── gemini.py        Gemini (google-genai) y errores explicados
│   └── secrets.py       clave en el Administrador de credenciales
├── ui/                interfaz gráfica (PySide6)
│   ├── main_window.py   ventana y flujo entre pantallas
│   ├── overview.py      contenido de la carpeta, navegación e instrucciones
│   ├── review.py        revisión de cambios estilo pull request
│   ├── ai_dialog.py     ajustes de Gemini
│   ├── workers.py       tareas en segundo plano
│   └── theme.py         tema oscuro
├── cli.py
└── selftest.py        comprobación del .exe empaquetado
```
</details>

## Licencia

[MIT](LICENSE) © 2026 Mihai Sebastian Burghelea
