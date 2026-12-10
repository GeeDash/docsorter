"""
DocSorter — Detección de duplicados y organización inteligente de archivos.

Uso: docsorter scan <carpeta> [opciones]
"""

import typer
from pathlib import Path
from rich.console import Console
from rich.panel import Panel

from .core.scanner import FileScanner
from .core.duplicates import DuplicateDetector
from .core.classifier import FileClassifier
from .core.organizer import FileOrganizer
from .core.report import ReportGenerator

from . import __version__

app = typer.Typer(help="DocSorter — Organiza y deduplica tu biblioteca de archivos", no_args_is_help=True)
console = Console()


def _version_callback(value: bool):
    if value:
        typer.echo(f"docsorter {__version__}")
        raise typer.Exit()


@app.callback()
def _main(
    version: bool = typer.Option(
        False, "--version", callback=_version_callback, is_eager=True, help="Muestra la versión y sale"
    ),
):
    """DocSorter — Organiza y deduplica tu biblioteca de archivos."""


@app.command()
def scan(
    folder: Path = typer.Argument(..., help="Carpeta a analizar"),
    output: Path = typer.Option(Path("./docsorter_output"), "--output", "-o", help="Carpeta de resultados"),
    move: bool = typer.Option(False, "--move", help="Organizar: COPIA los archivos a carpetas por autor/tema (los originales no se tocan)"),
    api_key: str = typer.Option(None, "--api-key", "-k", envvar="ANTHROPIC_API_KEY", help="API key de Anthropic"),
    threshold: int = typer.Option(90, "--threshold", "-t", help="Umbral similitud imágenes 0-100"),
    dry_run: bool = typer.Option(True, "--dry-run/--live", help="Simulación (no mueve nada)"),
    recursive: bool = typer.Option(True, "--recursive/--no-recursive", "-r", help="Buscar en subcarpetas"),
):
    """Escanea una carpeta, detecta duplicados y organiza archivos por autor/tema."""

    console.print(Panel.fit(
        f"[bold cyan]DocSorter[/bold cyan] [dim]v{__version__}[/dim]\n"
        "[dim]Detección de duplicados + organización inteligente[/dim]",
        border_style="cyan"
    ))

    if not folder.exists():
        console.print(f"[red]Error:[/red] La carpeta '{folder}' no existe.")
        raise typer.Exit(1)

    # 1. Escanear archivos
    console.print(f"\n[bold]1/4[/bold] Escaneando [cyan]{folder}[/cyan]...")
    scanner = FileScanner(folder, recursive=recursive)
    files = scanner.scan()
    console.print(f"   [green]✓[/green] {len(files)} archivos encontrados")

    if not files:
        console.print("[yellow]No se encontraron archivos soportados.[/yellow]")
        raise typer.Exit(0)

    # 2. Detectar duplicados
    console.print(f"\n[bold]2/4[/bold] Detectando duplicados...")
    detector = DuplicateDetector(image_threshold=threshold)
    duplicate_groups = detector.find_duplicates(files)
    dup_count = sum(len(g) - 1 for g in duplicate_groups)
    console.print(f"   [green]✓[/green] {len(duplicate_groups)} grupos de duplicados ({dup_count} archivos redundantes)")

    # 3. Clasificar por autor/tema
    console.print(f"\n[bold]3/4[/bold] Clasificando archivos...")
    classifier = FileClassifier(api_key=api_key)
    classified = classifier.classify_all(files)
    console.print(f"   [green]✓[/green] Clasificación completada")

    # 4. Generar reporte y (opcional) organizar
    console.print(f"\n[bold]4/4[/bold] Generando reporte...")
    output.mkdir(parents=True, exist_ok=True)

    report = ReportGenerator(output)
    report_path = report.generate(files, duplicate_groups, classified)
    console.print(f"   [green]✓[/green] Reporte guardado en [cyan]{report_path}[/cyan]")

    if move and not dry_run:
        console.print(f"\n[bold yellow]Organizando archivos (copia)...[/bold yellow]")
        organizer = FileOrganizer(output / "organized")
        organizer.organize(classified, duplicate_groups)
        console.print(f"   [green]✓[/green] Archivos organizados en [cyan]{output / 'organized'}[/cyan]")
    elif move and dry_run:
        console.print(f"\n[dim]Modo dry-run: usa --live para mover archivos realmente[/dim]")

    console.print(f"\n[bold green]¡Listo![/bold green] Revisa el reporte en [cyan]{report_path}[/cyan]\n")


@app.command()
def interactive(
    folder: Path = typer.Argument(..., help="Carpeta a analizar"),
    api_key: str = typer.Option(None, "--api-key", "-k", envvar="ANTHROPIC_API_KEY"),
    trash: bool = typer.Option(False, "--trash", help="Mover duplicados a la papelera"),
):
    """Modo interactivo: decide qué hacer con cada grupo de duplicados."""
    from .core.interactive import InteractiveMode
    InteractiveMode(folder, api_key, trash=trash).run()


if __name__ == "__main__":
    app()
