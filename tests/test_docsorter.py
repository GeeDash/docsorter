from pathlib import Path

from PIL import Image
from typer.testing import CliRunner

from docsorter.cli import app
from docsorter.core.classifier import FileClassifier, local_classify
from docsorter.core.duplicates import DuplicateDetector
from docsorter.core.organizer import FileOrganizer, sanitize_folder_name
from docsorter.core.report import ReportGenerator
from docsorter.core.scanner import FileScanner

runner = CliRunner()


def make_gradient(path: Path, size=(64, 64), checker=False):
    """Degradé horizontal, o un tablero de ajedrez si checker=True (imagen visualmente distinta)."""
    img = Image.new("RGB", size)
    px = img.load()
    for x in range(size[0]):
        for y in range(size[1]):
            if checker:
                v = 255 if ((x * 8 // size[0]) + (y * 8 // size[1])) % 2 == 0 else 0
                px[x, y] = (v, v, v)
            else:
                v = int(255 * x / size[0])
                px[x, y] = (v, v, v)
    img.save(path)


def test_scanner_ignores_unsupported_and_hashes(tmp_path):
    (tmp_path / "a.txt").write_text("hola")
    (tmp_path / "b.xyz").write_text("no soportado")
    files = FileScanner(tmp_path).scan()
    assert [f.filename for f in files] == ["a.txt"]
    assert len(files[0].content_hash) == 64


def test_exact_duplicates_with_different_names(tmp_path):
    (tmp_path / "uno.txt").write_text("mismo contenido")
    (tmp_path / "otro_nombre.txt").write_text("mismo contenido")
    (tmp_path / "distinto.txt").write_text("otro contenido")
    files = FileScanner(tmp_path).scan()
    groups = DuplicateDetector().find_duplicates(files)
    assert len(groups) == 1
    assert {f.filename for f in groups[0]} == {"uno.txt", "otro_nombre.txt"}
    assert groups[0][0].is_duplicate is False
    assert groups[0][1].is_duplicate is True


def test_perceptual_duplicates_across_formats(tmp_path):
    make_gradient(tmp_path / "foto.png", size=(64, 64))
    make_gradient(tmp_path / "foto_grande.png", size=(128, 128))  # misma imagen, otro tamaño
    make_gradient(tmp_path / "otra.png", size=(64, 64), checker=True)
    files = FileScanner(tmp_path).scan()
    groups = DuplicateDetector(image_threshold=90).find_duplicates(files)
    names = [{f.filename for f in g} for g in groups]
    assert {"foto.png", "foto_grande.png"} in names
    assert all("otra.png" not in n for n in names)


def test_local_classifier_author_and_topic(tmp_path):
    p = tmp_path / "Gabriel Garcia - Cien anos de soledad.txt"
    p.write_text("Una novela con un narrador y muchos personaje en una prosa memorable.")
    fi = FileScanner(tmp_path).scan()[0]
    result = local_classify(fi)
    assert result["author"] == "Gabriel Garcia"
    assert "Literatura" in result["topics"]


def test_classifier_works_without_api_key(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    (tmp_path / "notas.txt").write_text("python framework api función variable")
    files = FileScanner(tmp_path).scan()
    FileClassifier(api_key=None).classify_all(files)
    assert files[0].classification_source == "local"
    assert "Programación" in files[0].topics


def test_organizer_copies_and_keeps_originals(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "Ana Lopez - Notas.txt").write_text("hola")
    files = FileScanner(src).scan()
    FileClassifier(api_key=None).classify_all(files)
    out = tmp_path / "out"
    FileOrganizer(out).organize(files, [])
    assert (src / "Ana Lopez - Notas.txt").exists()  # original intacto
    assert any(out.rglob("Ana Lopez - Notas.txt"))


def test_sanitize_folder_name():
    assert sanitize_folder_name('a/b:c*"d') == "abcd"
    assert sanitize_folder_name("   ") == "Sin_nombre"


def test_report_escapes_html_in_filenames(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    evil = src / "<img src=x onerror=alert(1)>.txt"
    try:
        evil.write_text("x")
    except OSError:
        return  # el sistema de archivos no permite ese nombre (p. ej. Windows)
    files = FileScanner(src).scan()
    FileClassifier(api_key=None).classify_all(files)
    out = tmp_path / "out"
    out.mkdir()
    html_path = ReportGenerator(out).generate(files, [], files)
    content = html_path.read_text(encoding="utf-8")
    assert "<img src=x" not in content
    assert "&lt;img src=x" in content


def test_cli_scan_creates_report(tmp_path):
    src = tmp_path / "docs"
    src.mkdir()
    (src / "a.txt").write_text("contenido")
    (src / "b.txt").write_text("contenido")
    out = tmp_path / "out"
    result = runner.invoke(app, ["scan", str(src), "--output", str(out)])
    assert result.exit_code == 0, result.output
    assert (out / "docsorter_report.html").exists()
    assert (out / "docsorter_data.json").exists()


def test_cli_missing_folder_fails(tmp_path):
    result = runner.invoke(app, ["scan", str(tmp_path / "no_existe")])
    assert result.exit_code == 1


def test_cli_version():
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert "1.0.0" in result.output


def test_interactive_trash_requires_confirmation(tmp_path, monkeypatch):
    from docsorter.core import interactive

    for name in ("a.txt", "b.txt"):
        (tmp_path / name).write_text("duplicate")
    trashed = []
    monkeypatch.setattr(interactive, "send2trash", trashed.append)
    args = ["interactive", str(tmp_path), "--trash"]

    declined = runner.invoke(app, args, input="d\nn\n")
    assert declined.exit_code == 0, declined.output
    assert not trashed

    accepted = runner.invoke(app, args, input="d\ny\n")
    assert accepted.exit_code == 0, accepted.output
    assert len(trashed) == 1
    assert Path(trashed[0]) in (tmp_path / "a.txt", tmp_path / "b.txt")
    assert "Archivos enviados a la papelera" in accepted.output
    assert "Espacio liberado" not in accepted.output
    assert len(list(tmp_path.iterdir())) == 2  # mock does not move files


def test_interactive_trash_error_does_not_permanently_delete(tmp_path, monkeypatch):
    from docsorter.core import interactive

    for name in ("a.txt", "b.txt"):
        (tmp_path / name).write_text("duplicate")

    def unavailable(path):
        raise OSError("trash unavailable")

    monkeypatch.setattr(interactive, "send2trash", unavailable)
    result = runner.invoke(app, ["interactive", str(tmp_path), "--trash"], input="d\ny\n")

    assert result.exit_code == 0, result.output
    assert "trash unavailable" in result.output
    assert "Archivos enviados a la papelera: 0" in result.output
    assert len(list(tmp_path.iterdir())) == 2
