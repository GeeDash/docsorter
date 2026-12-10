# Contributing to DocSorter

Thanks for helping! Issues and pull requests are welcome, in English or Spanish.

## Setup

```bash
git clone https://github.com/GeeDash/docsorter && cd docsorter
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

## Guidelines

- Keep PRs small and focused; add or update a test for every behavior change.
- Never commit API keys, personal files or real documents. Tests use synthetic files created in a temp folder.
- The tool must stay **safe by default**: reporting and copying only; anything that deletes must ask for confirmation.
- Text extraction for a new format goes in `src/docsorter/core/classifier.py` (`extract_text`).

## Ideas for first contributions

- Text extraction for `.odt`, `.mobi` and `.rtf`.
- Optional `pillow-heif` support for `.heic` comparison.
- Trash/recycle-bin instead of permanent delete in interactive mode.
- English keywords for topic detection.
