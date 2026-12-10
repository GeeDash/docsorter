"""
Modo interactivo: muestra cada grupo de duplicados y pregunta qué hacer.
"""

import os
import shutil
from pathlib import Path

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.prompt import Prompt, Confirm

from .scanner import FileScanner
from .duplicates import DuplicateDetector
from .classifier import FileClassifier

console = Console()


class InteractiveMode:
    def __init__(self, folder: Path, api_key: str = None):
        self.folder = folder
        self.api_key = api_key

    def run(self):
        console.print(Panel.fit(
            "[bold cyan]DocSorter[/bold cyan] — Modo interactivo\n"
            "[dim]Revisa duplicados uno por uno y decide qué hacer[/dim]",
            border_style="cyan"
        ))

        # Escanear
        console.print(f"\nEscaneando [cyan]{self.folder}[/cyan]...")
        scanner = FileScanner(self.folder)
        files = scanner.scan()
        console.print(f"[green]✓[/green] {len(files)} archivos encontrados\n")

        # Duplicados
        detector = DuplicateDetector()
        groups = detector.find_duplicates(files)

        if not groups:
            console.print("[green]¡No se encontraron duplicados![/green]")
            return

        console.print(f"[yellow]Se encontraron {len(groups)} grupos de duplicados[/yellow]\n")

        deleted_count = 0
        freed_mb = 0.0

        for i, group in enumerate(groups, 1):
            original = group[0]
            dups = group[1:]

            console.print(f"\n[bold]Grupo {i}/{len(groups)}[/bold]")

            table = Table(show_header=True, header_style="bold dim")
            table.add_column("Rol", style="dim", width=10)
            table.add_column("Archivo")
            table.add_column("Tamaño", justify="right")
            table.add_column("Ruta", style="dim")

            table.add_row(
                "[green]ORIGINAL[/green]",
                original.filename,
                f"{original.size_mb:.2f} MB",
                str(original.path.parent),
            )
            for d in dups:
                table.add_row(
                    "[red]DUPLICADO[/red]",
                    d.filename,
                    f"{d.size_mb:.2f} MB",
                    str(d.path.parent),
                )

            console.print(table)

            action = Prompt.ask(
                "[bold]¿Qué hacemos?[/bold]",
                choices=["d", "s", "v", "q"],
                default="s",
                show_choices=True,
                show_default=True,
            )
            console.print("[dim]  d=eliminar duplicados, s=saltar, v=ver contenido, q=salir[/dim]")

            if action == "q":
                break
            elif action == "d":
                if Confirm.ask(f"  ¿Eliminar {len(dups)} archivo(s) duplicado(s)?", default=False):
                    for d in dups:
                        freed_mb += d.size_mb
                        try:
                            os.remove(d.path)
                            deleted_count += 1
                            console.print(f"  [red]✗[/red] Eliminado: {d.filename}")
                        except OSError as e:
                            console.print(f"  [yellow]Error al eliminar {d.filename}: {e}[/yellow]")
            elif action == "v":
                for d in dups:
                    console.print(f"  [dim]Ruta completa: {d.path}[/dim]")

        console.print(f"\n[bold green]Sesión completada[/bold green]")
        console.print(f"  Archivos eliminados: [red]{deleted_count}[/red]")
        console.print(f"  Espacio liberado: [cyan]{freed_mb:.2f} MB[/cyan]\n")
