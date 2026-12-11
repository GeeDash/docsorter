"""
FileClassifier: extrae autor, título y temas de los archivos.
Estrategia en capas:
  1. Claude API (si hay API key) — analiza contenido real
  2. Fallback local — metadatos + heurísticas en nombre/contenido
"""

import json
import os
import re
from pathlib import Path
from typing import Optional
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn

from .scanner import FileInfo


# ─────────────────────────────────────────────
# Extractores de texto por tipo de archivo
# ─────────────────────────────────────────────

def extract_text_pdf(path: Path, max_chars: int = 3000) -> str:
    try:
        import fitz  # PyMuPDF
        doc = fitz.open(str(path))
        text = ""
        for page in doc:
            text += page.get_text()
            if len(text) >= max_chars:
                break
        doc.close()
        return text[:max_chars]
    except Exception:
        return ""


def extract_text_docx(path: Path, max_chars: int = 3000) -> str:
    try:
        from docx import Document
        doc = Document(str(path))
        text = "\n".join(p.text for p in doc.paragraphs)
        # Intentar extraer autor de propiedades
        core_props = doc.core_properties
        author = core_props.author or ""
        title = core_props.title or ""
        prefix = ""
        if author:
            prefix += f"[META_AUTHOR: {author}] "
        if title:
            prefix += f"[META_TITLE: {title}] "
        return (prefix + text)[:max_chars]
    except Exception:
        return ""


def extract_text_odt(path: Path, max_chars: int = 3000) -> str:
    text_ns = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
    paragraphs = []
    remaining = max_chars
    if remaining <= 0:
        return ""
    try:
        with ZipFile(path) as document, document.open("content.xml") as content:
            for _, elem in ElementTree.iterparse(content, events=("end",)):
                if elem.tag == text_ns + "s":
                    count = int(elem.get(text_ns + "c", "1"))
                    elem.text = " " * min(count, remaining)
                elif elem.tag == text_ns + "tab":
                    elem.text = "\t"
                elif elem.tag == text_ns + "line-break":
                    elem.text = "\n"
                elif elem.tag in (text_ns + "p", text_ns + "h"):
                    if paragraphs:
                        remaining -= 1  # Salto entre párrafos.
                    paragraph = "".join(elem.itertext())[:remaining]
                    paragraphs.append(paragraph)
                    remaining -= len(paragraph)
                    if remaining <= 0:
                        break
                    elem.clear()
        return "\n".join(paragraphs)
    except (BadZipFile, OSError, KeyError, ValueError, RuntimeError, ElementTree.ParseError):
        return ""


def extract_text_epub(path: Path, max_chars: int = 3000) -> str:
    try:
        import ebooklib
        from ebooklib import epub
        import html
        import re as _re
        book = epub.read_epub(str(path))
        text = ""
        # Metadata
        title = book.get_metadata("DC", "title")
        creator = book.get_metadata("DC", "creator")
        if title:
            text += f"[META_TITLE: {title[0][0]}] "
        if creator:
            text += f"[META_AUTHOR: {creator[0][0]}] "
        for item in book.get_items_of_type(ebooklib.ITEM_DOCUMENT):
            content = item.get_content().decode("utf-8", errors="ignore")
            # Strip HTML
            content = _re.sub(r"<[^>]+>", " ", content)
            content = html.unescape(content)
            text += content
            if len(text) >= max_chars:
                break
        return text[:max_chars]
    except Exception:
        return ""


def extract_text_txt(path: Path, max_chars: int = 3000) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")[:max_chars]
    except Exception:
        return ""


def extract_text(fi: FileInfo, max_chars: int = 3000) -> str:
    """Despacha al extractor correcto según tipo/extensión."""
    ext = fi.extension
    if ext == ".pdf":
        return extract_text_pdf(fi.path, max_chars)
    elif ext in (".docx", ".doc"):
        return extract_text_docx(fi.path, max_chars)
    elif ext == ".odt":
        return extract_text_odt(fi.path, max_chars)
    elif ext in (".epub",):
        return extract_text_epub(fi.path, max_chars)
    elif ext in (".txt", ".md", ".rtf"):
        return extract_text_txt(fi.path, max_chars)
    return ""


# ─────────────────────────────────────────────
# Heurísticas locales (fallback sin API)
# ─────────────────────────────────────────────

# Patrones comunes de autor en nombres de archivo
FILENAME_AUTHOR_PATTERNS = [
    r"^([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+){1,3})\s*[-_]",  # "Autor - Titulo"
    r"[-_]\s*([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+){1,3})\s*$",  # "Titulo - Autor"
    r"\(([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+){1,3})\)",          # "(Autor)"
    r"by\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})",                                   # "by Author Name"
    r"(?:autor|author)[:\s]+([A-Za-záéíóúñÁÉÍÓÚÑ\s]+?)(?:\.|,|$)",                 # "autor: Nombre"
]

TOPIC_KEYWORDS = {
    "Programación": ["python", "java", "javascript", "código", "programar", "software", "algorithm", "data structure", "api", "framework", "código", "función", "variable"],
    "Ciencia": ["física", "química", "biología", "astronomía", "matemáticas", "cálculo", "álgebra", "teorema", "hypothesis", "experiment"],
    "Historia": ["historia", "guerra", "siglo", "revolución", "imperio", "civilización", "ancient", "medieval", "dynasty"],
    "Filosofía": ["filosofía", "ética", "moral", "existencia", "platón", "kant", "nietzsche", "ontología", "epistemología"],
    "Literatura": ["novela", "cuento", "poema", "poesía", "narrador", "personaje", "ficción", "prosa"],
    "Economía": ["economía", "mercado", "finanzas", "inversión", "capitalismo", "pib", "inflación", "moneda"],
    "Medicina": ["medicina", "enfermedad", "tratamiento", "diagnóstico", "síntoma", "farmacología", "anatomía", "patología"],
    "Derecho": ["ley", "derecho", "contrato", "constitución", "jurídico", "tribunal", "código civil", "legislación"],
    "Arte": ["arte", "pintura", "escultura", "diseño", "arquitectura", "música", "cine", "fotografía"],
    "Religión": ["dios", "biblia", "corán", "budismo", "religión", "fe", "oración", "espiritual"],
    "Tecnología": ["tecnología", "inteligencia artificial", "machine learning", "blockchain", "ciberseguridad", "red neuronal"],
    "Negocios": ["negocio", "empresa", "gestión", "liderazgo", "marketing", "estrategia", "startup", "emprendimiento"],
}


def local_classify(fi: FileInfo) -> dict:
    """Clasificación sin API: metadatos + heurísticas de nombre + contenido."""
    result = {"author": None, "title": None, "topics": [], "source": "local"}
    stem = fi.path.stem

    # 1. Autor desde nombre de archivo
    for pattern in FILENAME_AUTHOR_PATTERNS:
        m = re.search(pattern, stem, re.IGNORECASE)
        if m:
            candidate = m.group(1).strip()
            if 4 < len(candidate) < 60:
                result["author"] = candidate
                break

    # 2. Título = nombre del archivo limpio
    clean_title = re.sub(r"[_\-]+", " ", stem).strip()
    clean_title = re.sub(r"\s+", " ", clean_title)
    result["title"] = clean_title

    # 3. Temas desde contenido de texto
    text = extract_text(fi, max_chars=2000).lower()
    if text:
        for topic, keywords in TOPIC_KEYWORDS.items():
            hits = sum(1 for kw in keywords if kw in text)
            if hits >= 2:
                result["topics"].append(topic)
        result["topics"] = result["topics"][:3]

    # 4. Si aún no hay temas, inferir desde nombre
    if not result["topics"]:
        name_lower = stem.lower()
        for topic, keywords in TOPIC_KEYWORDS.items():
            for kw in keywords:
                if kw in name_lower:
                    result["topics"].append(topic)
                    break
        result["topics"] = result["topics"][:2]

    if not result["topics"]:
        result["topics"] = ["General"]

    return result


# ─────────────────────────────────────────────
# Clasificador principal
# ─────────────────────────────────────────────

CLASSIFY_PROMPT = """Analiza el siguiente fragmento de texto de un archivo y extrae:
1. Autor (persona que escribió el contenido, NO el creador del archivo digital)
2. Título del documento o libro
3. Temas principales (máximo 3, en español, concisos)
4. Idioma principal (español/inglés/otro)

Responde SOLO con JSON válido, sin explicaciones ni markdown:
{
  "author": "Nombre Apellido" o null,
  "title": "Título del documento" o null,
  "topics": ["tema1", "tema2"],
  "language": "español"
}

Si no puedes determinar con certeza algún campo, usa null.
El texto a analizar es:

"""

# Modelo usado para clasificar con la API. Se puede cambiar con la variable DOCSORTER_MODEL.
DEFAULT_MODEL = "claude-sonnet-5-5"


class FileClassifier:
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        self._client = None
        if self.api_key:
            try:
                import anthropic
                self._client = anthropic.Anthropic(api_key=self.api_key)
            except ImportError:
                self._client = None

    def classify_all(self, files: list[FileInfo]) -> list[FileInfo]:
        """Clasifica todos los archivos e inyecta los resultados en FileInfo."""
        # Solo clasificamos documentos y libros (no imágenes)
        classifiable = [f for f in files if f.file_type in ("document", "book")]
        images = [f for f in files if f.file_type == "image"]

        # Imágenes: solo nombre
        for fi in images:
            fi.title = re.sub(r"[_\-]+", " ", fi.path.stem).strip()
            fi.topics = ["Imagen"]
            fi.classification_source = "filename"

        with Progress(
            SpinnerColumn(),
            TextColumn("   [dim]{task.description}[/dim]"),
            BarColumn(),
            TaskProgressColumn(),
            transient=True,
        ) as progress:
            task = progress.add_task("Clasificando...", total=len(classifiable))
            for fi in classifiable:
                self._classify_one(fi)
                progress.advance(task)

        return files

    def _classify_one(self, fi: FileInfo):
        """Clasifica un solo archivo, con fallback."""
        text = extract_text(fi, max_chars=2500)

        if self._client and text.strip():
            result = self._classify_with_api(text, fi)
            if result:
                fi.author = result.get("author")
                fi.title = result.get("title") or re.sub(r"[_\-]+", " ", fi.path.stem)
                fi.topics = result.get("topics") or ["General"]
                fi.language = result.get("language")
                fi.classification_source = "api"
                return

        # Fallback local
        local = local_classify(fi)
        fi.author = local["author"]
        fi.title = local["title"]
        fi.topics = local["topics"]
        fi.classification_source = "local"

    def _classify_with_api(self, text: str, fi: FileInfo) -> Optional[dict]:
        """Llama a Claude API y parsea la respuesta."""
        try:
            message = self._client.messages.create(
                model=os.environ.get("DOCSORTER_MODEL", DEFAULT_MODEL),
                max_tokens=300,
                messages=[{
                    "role": "user",
                    "content": CLASSIFY_PROMPT + text[:2000]
                }]
            )
            raw = message.content[0].text.strip()
            # Limpiar posibles fences markdown
            raw = re.sub(r"```json|```", "", raw).strip()
            data = json.loads(raw)
            return data
        except Exception:
            return None
