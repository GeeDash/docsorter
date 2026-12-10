"""
ReportGenerator: crea un reporte HTML interactivo y un JSON de resultados.
"""

import html
import json
from datetime import datetime
from pathlib import Path
from collections import defaultdict

from .scanner import FileInfo


def _escape(obj):
    """Escapa recursivamente todo texto que irá al HTML (nombres de archivo, autores, temas...).

    Los nombres de archivo y los textos extraídos de documentos no son confiables:
    sin escapar, un archivo con nombre `<img onerror=...>.pdf` ejecutaría código al abrir el reporte.
    """
    if isinstance(obj, str):
        return html.escape(obj, quote=True)
    if isinstance(obj, dict):
        return {_escape(k): _escape(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_escape(v) for v in obj]
    return obj


class ReportGenerator:
    def __init__(self, output_dir: Path):
        self.output_dir = output_dir

    def generate(self, files: list[FileInfo], duplicate_groups: list[list[FileInfo]], classified: list[FileInfo]) -> Path:
        """Genera reporte HTML y JSON. Retorna ruta del HTML."""
        report_path = self.output_dir / "docsorter_report.html"
        json_path = self.output_dir / "docsorter_data.json"

        data = self._build_data(files, duplicate_groups)
        
        # Guardar JSON
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2, default=str)

        # Generar HTML
        html_doc = self._render_html(data)
        with open(report_path, "w", encoding="utf-8") as f:
            f.write(html_doc)

        return report_path

    def _build_data(self, files: list[FileInfo], duplicate_groups: list[list[FileInfo]]) -> dict:
        total_size = sum(f.size_bytes for f in files)
        dup_size = sum(
            sum(f.size_bytes for f in g[1:])
            for g in duplicate_groups
        )

        by_topic = defaultdict(list)
        by_author = defaultdict(list)
        for fi in files:
            author_key = fi.author or "Desconocido"
            by_author[author_key].append(fi.filename)
            for topic in (fi.topics or ["General"]):
                by_topic[topic].append(fi.filename)

        dup_data = []
        for g in duplicate_groups:
            dup_data.append({
                "group_id": g[0].duplicate_group_id,
                "original": {"name": g[0].filename, "path": str(g[0].path), "size_mb": round(g[0].size_mb, 2)},
                "duplicates": [
                    {"name": f.filename, "path": str(f.path), "size_mb": round(f.size_mb, 2)}
                    for f in g[1:]
                ],
                "wasted_mb": round(sum(f.size_mb for f in g[1:]), 2),
            })

        all_files_data = [
            {
                "name": f.filename,
                "path": str(f.path),
                "type": f.file_type,
                "size_mb": round(f.size_mb, 2),
                "author": f.author,
                "title": f.title,
                "topics": f.topics,
                "language": f.language,
                "is_duplicate": f.is_duplicate,
                "classification_source": f.classification_source,
            }
            for f in files
        ]

        return {
            "generated_at": datetime.now().isoformat(),
            "summary": {
                "total_files": len(files),
                "total_size_mb": round(total_size / (1024**2), 2),
                "duplicate_groups": len(duplicate_groups),
                "duplicate_files": sum(len(g) - 1 for g in duplicate_groups),
                "wasted_size_mb": round(dup_size / (1024**2), 2),
                "by_type": {
                    t: sum(1 for f in files if f.file_type == t)
                    for t in ["document", "image", "book"]
                },
            },
            "by_topic": {k: v for k, v in sorted(by_topic.items())},
            "by_author": {k: v for k, v in sorted(by_author.items())},
            "duplicate_groups": dup_data,
            "files": all_files_data,
        }

    def _render_html(self, data: dict) -> str:
        data = _escape(data)
        s = data["summary"]
        
        # Cards de resumen
        def card(label, value, color="cyan"):
            return f'<div class="card"><span class="val" style="color:{color}">{value}</span><span class="lbl">{label}</span></div>'

        summary_cards = "".join([
            card("Archivos totales", s["total_files"]),
            card("Tamaño total", f"{s['total_size_mb']} MB"),
            card("Grupos duplicados", s["duplicate_groups"], "#f59e0b"),
            card("Espacio desperdiciado", f"{s['wasted_size_mb']} MB", "#ef4444"),
            card("Documentos", s["by_type"]["document"], "#6366f1"),
            card("Imágenes", s["by_type"]["image"], "#22c55e"),
            card("Libros", s["by_type"]["book"], "#ec4899"),
        ])

        # Tabla de duplicados
        dup_rows = ""
        for g in data["duplicate_groups"]:
            dup_list = "<br>".join(f'<span class="dup-name">{d["name"]}</span> ({d["size_mb"]} MB)' for d in g["duplicates"])
            dup_rows += f"""
            <tr>
              <td><strong>{g["original"]["name"]}</strong><br><small class="path">{g["original"]["path"]}</small></td>
              <td>{dup_list if dup_list else "—"}</td>
              <td class="warn">{g["wasted_mb"]} MB</td>
            </tr>"""

        # Por tema
        topic_items = ""
        for topic, files in data["by_topic"].items():
            topic_items += f'<li><span class="badge">{topic}</span> <span class="count">{len(files)} archivos</span></li>'

        # Por autor
        author_items = ""
        for author, files in list(data["by_author"].items())[:30]:
            author_items += f'<li><strong>{author}</strong> — {len(files)} archivo(s)</li>'

        # Tabla de todos los archivos
        file_rows = ""
        for f in data["files"][:200]:  # Limitar a 200 para performance del HTML
            dup_badge = '<span class="badge-dup">DUP</span>' if f["is_duplicate"] else ""
            src_icon = {"api": "🤖", "local": "🔍", "filename": "📄", "metadata": "📋", "none": "—"}.get(f["classification_source"], "?")
            topics_str = ", ".join(f["topics"]) if f["topics"] else "—"
            file_rows += f"""
            <tr>
              <td>{dup_badge} {f["name"]}</td>
              <td><span class="type-badge type-{f['type']}">{f['type']}</span></td>
              <td>{f["author"] or "—"}</td>
              <td>{topics_str}</td>
              <td>{f["size_mb"]} MB</td>
              <td title="fuente: {f['classification_source']}">{src_icon}</td>
            </tr>"""

        generated_at = data["generated_at"][:19].replace("T", " ")

        return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>DocSorter — Reporte</title>
<style>
  @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;700&family=Syne:wght@400;700;800&display=swap');
  
  *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
  
  :root {{
    --bg: #0d0f14;
    --surface: #161a22;
    --border: #252b38;
    --text: #e2e8f0;
    --muted: #64748b;
    --cyan: #22d3ee;
    --amber: #f59e0b;
    --red: #ef4444;
    --green: #22c55e;
    --purple: #a855f7;
  }}

  body {{
    background: var(--bg);
    color: var(--text);
    font-family: 'Syne', sans-serif;
    min-height: 100vh;
    padding: 2rem;
  }}

  header {{
    border-bottom: 1px solid var(--border);
    padding-bottom: 1.5rem;
    margin-bottom: 2rem;
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
  }}

  header h1 {{
    font-size: 2rem;
    font-weight: 800;
    letter-spacing: -0.04em;
    color: var(--cyan);
  }}

  header h1 span {{ color: var(--text); }}

  .meta {{ font-size: 0.75rem; color: var(--muted); font-family: 'JetBrains Mono', monospace; }}

  section {{ margin-bottom: 3rem; }}
  
  h2 {{
    font-size: 1rem;
    font-weight: 700;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: var(--muted);
    margin-bottom: 1rem;
    padding-left: 0.75rem;
    border-left: 3px solid var(--cyan);
  }}

  .cards {{
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
    gap: 1rem;
  }}

  .card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 1rem;
    display: flex;
    flex-direction: column;
    gap: 0.25rem;
  }}

  .val {{
    font-size: 1.75rem;
    font-weight: 800;
    font-family: 'JetBrains Mono', monospace;
    color: var(--cyan);
  }}

  .lbl {{ font-size: 0.7rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.08em; }}

  table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 0.85rem;
  }}

  thead th {{
    background: var(--surface);
    padding: 0.6rem 0.75rem;
    text-align: left;
    font-size: 0.7rem;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--muted);
    border-bottom: 1px solid var(--border);
    position: sticky;
    top: 0;
  }}

  tbody tr:hover {{ background: #1a1f2c; }}

  td {{
    padding: 0.6rem 0.75rem;
    border-bottom: 1px solid var(--border);
    vertical-align: top;
  }}

  .warn {{ color: var(--amber); font-family: 'JetBrains Mono', monospace; }}
  .path {{ font-size: 0.7rem; color: var(--muted); font-family: 'JetBrains Mono', monospace; word-break: break-all; }}
  .dup-name {{ font-family: 'JetBrains Mono', monospace; font-size: 0.8rem; color: var(--amber); }}

  .badge {{
    display: inline-block;
    background: #1e2533;
    border: 1px solid var(--border);
    border-radius: 4px;
    padding: 0.15rem 0.5rem;
    font-size: 0.75rem;
    color: var(--cyan);
    font-family: 'JetBrains Mono', monospace;
  }}

  .badge-dup {{
    background: #3b1010;
    border: 1px solid var(--red);
    border-radius: 4px;
    padding: 0.1rem 0.35rem;
    font-size: 0.65rem;
    color: var(--red);
    font-family: 'JetBrains Mono', monospace;
  }}

  .type-badge {{
    border-radius: 4px;
    padding: 0.1rem 0.4rem;
    font-size: 0.7rem;
    font-family: 'JetBrains Mono', monospace;
  }}
  .type-document {{ background: #1e1a33; color: var(--purple); }}
  .type-image {{ background: #0f2a1a; color: var(--green); }}
  .type-book {{ background: #2a1a1f; color: #fb7185; }}

  .count {{ color: var(--muted); font-size: 0.8rem; }}

  ul {{ list-style: none; padding: 0; display: flex; flex-wrap: wrap; gap: 0.5rem; }}
  ul li {{ background: var(--surface); border: 1px solid var(--border); border-radius: 6px; padding: 0.4rem 0.75rem; font-size: 0.8rem; }}

  .two-col {{ display: grid; grid-template-columns: 1fr 1fr; gap: 2rem; }}

  .search-bar {{
    width: 100%;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 0.6rem 1rem;
    color: var(--text);
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.85rem;
    margin-bottom: 1rem;
    outline: none;
  }}

  .search-bar:focus {{ border-color: var(--cyan); }}

  .table-wrap {{ overflow-x: auto; max-height: 500px; overflow-y: auto; border: 1px solid var(--border); border-radius: 8px; }}

  @media (max-width: 768px) {{
    .two-col {{ grid-template-columns: 1fr; }}
    body {{ padding: 1rem; }}
  }}
</style>
</head>
<body>

<header>
  <div>
    <h1>Doc<span>Sorter</span></h1>
    <p style="color:var(--muted);font-size:0.8rem;margin-top:0.25rem">Reporte de análisis de archivos</p>
  </div>
  <div class="meta">Generado: {generated_at}</div>
</header>

<section>
  <h2>Resumen</h2>
  <div class="cards">{summary_cards}</div>
</section>

{"" if not data["duplicate_groups"] else f'''
<section>
  <h2>Grupos de duplicados ({len(data["duplicate_groups"])})</h2>
  <div class="table-wrap">
    <table>
      <thead><tr><th>Original</th><th>Duplicado(s)</th><th>Espacio desperdiciado</th></tr></thead>
      <tbody>{dup_rows}</tbody>
    </table>
  </div>
</section>
'''}

<section>
  <h2>Clasificación</h2>
  <div class="two-col">
    <div>
      <h2 style="border-color:var(--purple)">Por tema</h2>
      <ul>{topic_items}</ul>
    </div>
    <div>
      <h2 style="border-color:var(--amber)">Por autor</h2>
      <ul>{author_items}</ul>
    </div>
  </div>
</section>

<section>
  <h2>Todos los archivos</h2>
  <input class="search-bar" type="text" id="search" placeholder="Buscar por nombre, autor, tema..." oninput="filterTable()">
  <div class="table-wrap">
    <table id="file-table">
      <thead>
        <tr>
          <th>Archivo</th><th>Tipo</th><th>Autor</th><th>Temas</th><th>Tamaño</th><th>Fuente</th>
        </tr>
      </thead>
      <tbody id="file-tbody">{file_rows}</tbody>
    </table>
  </div>
  <p style="color:var(--muted);font-size:0.75rem;margin-top:0.5rem">
    Mostrando hasta 200 archivos. Ver <code>docsorter_data.json</code> para datos completos.
  </p>
</section>

<script>
function filterTable() {{
  const q = document.getElementById('search').value.toLowerCase();
  const rows = document.querySelectorAll('#file-tbody tr');
  rows.forEach(r => {{
    r.style.display = r.textContent.toLowerCase().includes(q) ? '' : 'none';
  }});
}}
</script>
</body>
</html>"""
