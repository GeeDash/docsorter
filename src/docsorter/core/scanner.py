"""
Scanner: descubre y extrae metadata básica de todos los archivos soportados.
"""

import hashlib
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn


SUPPORTED_EXTENSIONS = {
    # Documentos
    ".pdf": "document",
    ".docx": "document",
    ".doc": "document",
    ".txt": "document",
    ".md": "document",
    ".odt": "document",
    ".rtf": "document",
    # Imágenes
    ".jpg": "image",
    ".jpeg": "image",
    ".png": "image",
    ".webp": "image",
    ".gif": "image",
    ".bmp": "image",
    ".tiff": "image",
    ".tif": "image",
    ".heic": "image",
    # Libros
    ".epub": "book",
    ".mobi": "book",
    ".azw": "book",
    ".fb2": "book",
}


@dataclass
class FileInfo:
    path: Path
    file_type: str          # document | image | book
    extension: str
    size_bytes: int
    content_hash: str       # SHA256 del contenido raw
    
    # Rellenados por el classifier
    author: Optional[str] = None
    title: Optional[str] = None
    topics: list[str] = field(default_factory=list)
    language: Optional[str] = None
    classification_source: str = "none"  # api | local | metadata | filename

    # Rellenados por el detector
    is_duplicate: bool = False
    duplicate_group_id: Optional[str] = None
    perceptual_hash: Optional[str] = None  # Solo imágenes

    def __hash__(self):
        return hash(self.path)

    @property
    def filename(self) -> str:
        return self.path.name

    @property
    def size_mb(self) -> float:
        return self.size_bytes / (1024 * 1024)


class FileScanner:
    def __init__(self, root: Path, recursive: bool = True):
        self.root = root
        self.recursive = recursive

    def scan(self) -> list[FileInfo]:
        """Escanea la carpeta y retorna lista de FileInfo."""
        paths = self._collect_paths()
        files = []

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            transient=True,
        ) as progress:
            task = progress.add_task("   Leyendo archivos...", total=len(paths))
            for p in paths:
                fi = self._process_file(p)
                if fi:
                    files.append(fi)
                progress.advance(task)

        return files

    def _collect_paths(self) -> list[Path]:
        pattern = "**/*" if self.recursive else "*"
        all_paths = []
        for p in self.root.glob(pattern):
            if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS:
                all_paths.append(p)
        return all_paths

    def _process_file(self, path: Path) -> Optional[FileInfo]:
        try:
            ext = path.suffix.lower()
            file_type = SUPPORTED_EXTENSIONS.get(ext, "document")
            size = path.stat().st_size
            content_hash = self._hash_file(path)

            return FileInfo(
                path=path,
                file_type=file_type,
                extension=ext,
                size_bytes=size,
                content_hash=content_hash,
            )
        except (OSError, PermissionError):
            return None

    @staticmethod
    def _hash_file(path: Path, chunk_size: int = 65536) -> str:
        """SHA256 del contenido completo del archivo."""
        h = hashlib.sha256()
        try:
            with open(path, "rb") as f:
                while chunk := f.read(chunk_size):
                    h.update(chunk)
        except OSError:
            return ""
        return h.hexdigest()
