"""
DuplicateDetector: detecta duplicados exactos (por hash SHA256) y
duplicados visuales en imágenes (por perceptual hash).
"""

from collections import defaultdict
from pathlib import Path
from typing import Optional
import uuid

from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn

from .scanner import FileInfo


class DuplicateDetector:
    def __init__(self, image_threshold: int = 90):
        """
        image_threshold: 0-100, qué tan similares deben ser dos imágenes
        para considerarse duplicados (100 = idénticas en contenido visual).
        """
        self.image_threshold = image_threshold
        # Convertir a distancia hamming max (imagehash usa 0=igual, mayor=diferente)
        # threshold 90% → max_distance ~6 en hash de 64 bits
        self.max_hamming = int((1 - image_threshold / 100) * 64)

    def find_duplicates(self, files: list[FileInfo]) -> list[list[FileInfo]]:
        """
        Retorna lista de grupos: cada grupo tiene ≥2 archivos duplicados.
        El primer elemento del grupo es el 'original' (más grande / más antiguo).
        """
        groups = []

        # Fase 1: duplicados exactos por hash SHA256 (todos los tipos)
        exact_groups = self._find_exact_duplicates(files)
        groups.extend(exact_groups)

        # Marcar los ya procesados
        exact_files = set()
        for g in exact_groups:
            for f in g:
                exact_files.add(f.path)

        # Fase 2: duplicados perceptuales en imágenes (no exactos)
        images = [f for f in files if f.file_type == "image" and f.path not in exact_files]
        if images:
            perceptual_groups = self._find_perceptual_duplicates(images)
            groups.extend(perceptual_groups)

        # Asignar IDs y marcar
        for group in groups:
            gid = str(uuid.uuid4())[:8]
            for fi in group:
                fi.is_duplicate = True
                fi.duplicate_group_id = gid
            # El primero del grupo es el "original"
            group[0].is_duplicate = False  # es el que se conserva

        return groups

    def _find_exact_duplicates(self, files: list[FileInfo]) -> list[list[FileInfo]]:
        hash_map: dict[str, list[FileInfo]] = defaultdict(list)
        for fi in files:
            if fi.content_hash:
                hash_map[fi.content_hash].append(fi)

        groups = []
        for h, group in hash_map.items():
            if len(group) >= 2:
                # Ordenar: el más grande primero (probablemente el original)
                group.sort(key=lambda f: f.size_bytes, reverse=True)
                groups.append(group)
        return groups

    def _find_perceptual_duplicates(self, images: list[FileInfo]) -> list[list[FileInfo]]:
        """Usa imagehash para detectar imágenes visualmente similares."""
        try:
            import imagehash
            from PIL import Image
        except ImportError:
            return []

        hashes: list[tuple[FileInfo, object]] = []

        with Progress(
            SpinnerColumn(),
            TextColumn("   [dim]Calculando hashes visuales...[/dim]"),
            BarColumn(),
            TaskProgressColumn(),
            transient=True,
        ) as progress:
            task = progress.add_task("", total=len(images))
            for fi in images:
                try:
                    img = Image.open(fi.path)
                    ph = imagehash.phash(img)
                    fi.perceptual_hash = str(ph)
                    hashes.append((fi, ph))
                except Exception:
                    pass
                progress.advance(task)

        # Agrupar por similitud (n² pero suficiente para colecciones personales)
        used = set()
        groups = []

        for i, (fi_a, hash_a) in enumerate(hashes):
            if id(fi_a) in used:
                continue
            group = [fi_a]
            for j, (fi_b, hash_b) in enumerate(hashes):
                if i == j or id(fi_b) in used:
                    continue
                if (hash_a - hash_b) <= self.max_hamming:
                    group.append(fi_b)
                    used.add(id(fi_b))
            if len(group) >= 2:
                used.add(id(fi_a))
                group.sort(key=lambda f: f.size_bytes, reverse=True)
                groups.append(group)

        return groups
