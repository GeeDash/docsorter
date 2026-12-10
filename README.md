# DocSorter

**Find duplicate files and organize your documents, books and images by author and topic.**
Works offline; optionally uses the Claude API for more accurate classification.

*Español: [ver más abajo](#español).*

## Features

- **Exact duplicates** by SHA-256, even when file names differ.
- **Visually similar images** by perceptual hashing (same photo as JPG/PNG, resized, re-saved).
- **Author and topic detection** from the real content (PDF, DOCX, EPUB, TXT/MD), with local heuristics as an offline fallback.
- **Interactive HTML report** (search + filters) and a full JSON export.
- **Safe by default**: it only reports. Organizing **copies** files into `Por_Autor/` and `Por_Tema/`; originals are never moved or deleted.

## Install

```bash
pip install docsorter          # offline mode (local heuristics)
pip install "docsorter[ai]"    # + Claude API classification
```

Requires Python 3.9+.

## Usage

```bash
# Analyze a folder and write a report (nothing is copied or moved)
docsorter scan ~/Documents

# Copy files into an organized structure (originals are untouched)
docsorter scan ~/Documents --output ./organized --move --live

# Review duplicate groups one by one (can delete files, always asks first)
docsorter interactive ~/Documents
# Use the OS recycle bin for confirmed duplicate removals
docsorter interactive ~/Documents --trash
```

Open `docsorter_output/docsorter_report.html` in your browser.

### Classification with Claude (optional)

```bash
pip install "docsorter[ai]"
export ANTHROPIC_API_KEY=...     # use the environment variable, not --api-key
docsorter scan ~/Documents
```

- The model can be changed with `DOCSORTER_MODEL`.
- **Privacy:** with an API key set, the first ~2,000 characters of each document are sent to the Anthropic API. Without a key nothing leaves your machine.
- Passing `--api-key` on the command line works, but it ends up in your shell history. Prefer the environment variable.

### Options

```
docsorter scan --help

  folder               Folder to analyze
  --output, -o         Output folder            [default: ./docsorter_output]
  --move               Organize: COPY files into author/topic folders
  --live / --dry-run   Actually write files     [default: dry-run]
  --threshold, -t      Image similarity 0-100   [default: 90]
  --recursive / --no-recursive                  [default: recursive]
  --api-key, -k        Anthropic API key (or ANTHROPIC_API_KEY)
```

Supported types: documents (`.pdf .docx .doc .txt .md .odt .rtf`), images
(`.jpg .jpeg .png .webp .gif .bmp .tiff .heic`), books (`.epub .mobi .azw .fb2`).
Text extraction currently covers PDF, DOCX, EPUB, TXT, MD and RTF; other formats are
classified from the file name. `.heic` images need an extra decoder (`pillow-heif`) to be compared visually.

## Output

```
docsorter_output/
├── docsorter_report.html
├── docsorter_data.json
└── organized/               (only with --move --live)
    ├── Por_Autor/
    ├── Por_Tema/
    └── Duplicados/grupo_<id>/{original,duplicados}/
```

## Development

```bash
git clone https://github.com/GeeDash/docsorter && cd docsorter
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

Contributions are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md). Good first issues are labeled in the tracker.

## License

MIT — see [LICENSE](LICENSE).

---

## Español

**DocSorter** detecta archivos duplicados y organiza documentos, libros e imágenes por autor y tema.
Funciona sin conexión; opcionalmente usa la API de Claude para clasificar mejor.

```bash
pip install docsorter
docsorter scan /ruta/a/tu/carpeta                      # solo analiza y genera el reporte
docsorter scan /ruta --output ./organizado --move --live   # COPIA a carpetas por autor/tema
docsorter interactive /ruta                            # revisa duplicados uno por uno
```

- Por defecto es **dry-run**: no escribe nada hasta que uses `--live`.
- `--move` **copia** los archivos; tus originales no se tocan.
- El modo interactivo puede **eliminar** duplicados, siempre con confirmación: haz backup antes. Usa `docsorter interactive /ruta --trash` para moverlos a la papelera del sistema. Si la papelera no está disponible, el archivo no se elimina de forma permanente.
- Para usar Claude: `pip install "docsorter[ai]"` y define `ANTHROPIC_API_KEY`. Se envían los primeros ~2.000 caracteres de cada documento a la API; sin clave, nada sale de tu equipo.
