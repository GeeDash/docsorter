"""
FileOrganizer: mueve o copia archivos a una estructura organizada.
Estructura de salida:
  organized/
    Por_Autor/
      Nombre_Autor/
        archivo.pdf
    Por_Tema/
      Programacion/
        archivo.pdf
    Sin_Clasificar/
    Duplicados/
      grupo_abc123/
        original/
        duplicados/
"""

import shutil
import re
from pathlib import Path
from typing import Optional

from rich.console import Console

from .scanner import FileInfo

console = Console()


def sanitize_folder_name(name: str) -> str:
    """Convierte un nombre en un nombre de carpeta válido."""
    name = re.sub(r'[<>:"/\\|?*]', "", name)
    name = re.sub(r"\s+", "_", name.strip())
    return name[:60] or "Sin_nombre"


class FileOrganizer:
    def __init__(self, output_root: Path):
        self.root = output_root
        self.root.mkdir(parents=True, exist_ok=True)

    def organize(self, files: list[FileInfo], duplicate_groups: list[list[FileInfo]], copy: bool = True):
        """
        Organiza archivos. Si copy=True, copia (no mueve), preservando originales.
        """
        op = shutil.copy2 if copy else shutil.move

        # Organizar por autor y tema
        for fi in files:
            if fi.is_duplicate:
                continue  # Los duplicados van aparte
            self._place_file(fi, op)

        # Organizar duplicados
        for group in duplicate_groups:
            if not group:
                continue
            gid = group[0].duplicate_group_id or "unknown"
            group_dir = self.root / "Duplicados" / f"grupo_{gid}"

            # Original
            original = group[0]
            orig_dir = group_dir / "original"
            orig_dir.mkdir(parents=True, exist_ok=True)
            dest = orig_dir / original.filename
            self._safe_op(op, original.path, dest)

            # Duplicados
            dup_dir = group_dir / "duplicados"
            dup_dir.mkdir(parents=True, exist_ok=True)
            for dup in group[1:]:
                dest = dup_dir / dup.filename
                self._safe_op(op, dup.path, dest)

    def _place_file(self, fi: FileInfo, op):
        # Por autor
        author_dir = self._author_dir(fi)
        author_dir.mkdir(parents=True, exist_ok=True)
        self._safe_op(op, fi.path, author_dir / fi.filename)

        # Por tema (solo copia, no mueve dos veces)
        for topic in (fi.topics or ["General"]):
            topic_dir = self.root / "Por_Tema" / sanitize_folder_name(topic)
            topic_dir.mkdir(parents=True, exist_ok=True)
            # Aquí siempre copiamos (para que aparezca en ambas categorías)
            dest = topic_dir / fi.filename
            if not dest.exists():
                try:
                    shutil.copy2(fi.path, dest)
                except Exception:
                    pass

    def _author_dir(self, fi: FileInfo) -> Path:
        author = fi.author
        if author:
            folder = sanitize_folder_name(author)
        else:
            folder = "Autor_Desconocido"
        return self.root / "Por_Autor" / folder

    @staticmethod
    def _safe_op(op, src: Path, dest: Path):
        if dest.exists():
            # Renombrar para no pisar
            stem = dest.stem
            suffix = dest.suffix
            i = 1
            while dest.exists():
                dest = dest.parent / f"{stem}_{i}{suffix}"
                i += 1
        try:
            op(str(src), str(dest))
        except Exception as e:
            console.print(f"   [dim red]Warning: no se pudo mover {src.name}: {e}[/dim red]")
