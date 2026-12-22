import pytest

from docsorter.core.classifier import local_classify
from docsorter.core.scanner import FileScanner


@pytest.mark.parametrize(
    ("text", "topic"),
    [
        ("An exercise in programming explains source code.", "Programación"),
        ("Physics and chemistry are two sciences.", "Ciencia"),
        ("A chapter on history covers an ancient empire.", "Historia"),
        ("Philosophy includes ethics and ontology.", "Filosofía"),
        ("The narrator reads poetry and a short story.", "Literatura"),
        ("An introduction to economics compares inflation and currency.", "Economía"),
        ("A glossary lists anatomy and pharmacology.", "Medicina"),
        ("Notes compare legislation and a court ruling.", "Derecho"),
        ("A guide to painting and sculpture.", "Arte"),
        ("The text describes prayer and worship.", "Religión"),
        ("Examples of artificial intelligence and a neural network.", "Tecnología"),
        ("Leadership and management shape a business plan.", "Negocios"),
    ],
)
def test_english_topic_from_text(tmp_path, text, topic):
    (tmp_path / "document.txt").write_text(text, encoding="utf-8")
    result = local_classify(FileScanner(tmp_path).scan()[0])
    assert result["topics"] == [topic]
    assert result["source"] == "local"


@pytest.mark.parametrize(
    ("filename", "text", "topic"),
    [
        ("painting.txt", "", "Arte"),
        ("cart_parts.txt", "", "General"),
        ("document.txt", "Painting, painting.", "General"),
    ],
)
def test_english_topic_filename_and_content_threshold(tmp_path, filename, text, topic):
    (tmp_path / filename).write_text(text, encoding="utf-8")
    result = local_classify(FileScanner(tmp_path).scan()[0])
    assert result["topics"] == [topic]
