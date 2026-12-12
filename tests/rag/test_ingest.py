"""
Tests for rag/ingest.py — P6-1.
"""
import tempfile
from pathlib import Path

import pytest

from rag.ingest import chunk_text, load_documents, parse_document, DocumentChunk


class TestParseDocument:
    def test_parses_markdown(self, tmp_path):
        md = tmp_path / "test.md"
        md.write_text("# Hello\n\nThis is a test document.", encoding="utf-8")
        result = parse_document(md)
        assert result is not None
        assert "Hello" in result

    def test_parses_txt(self, tmp_path):
        txt = tmp_path / "test.txt"
        txt.write_text("Plain text content.", encoding="utf-8")
        result = parse_document(txt)
        assert result == "Plain text content."

    def test_skips_unsupported_extension(self, tmp_path):
        f = tmp_path / "test.csv"
        f.write_text("a,b,c", encoding="utf-8")
        result = parse_document(f)
        assert result is None

    def test_returns_none_for_empty_file(self, tmp_path):
        f = tmp_path / "empty.md"
        f.write_text("", encoding="utf-8")
        result = parse_document(f)
        assert result is None

    def test_pdf_skipped_gracefully(self, tmp_path):
        f = tmp_path / "file.pdf"
        f.write_bytes(b"%PDF-1.4 fake")
        result = parse_document(f)
        assert result is None


class TestChunkText:
    def test_produces_chunks(self):
        text = " ".join(["word"] * 300)
        chunks = chunk_text(text, source_file="test.md", doc_id="doc-001")
        assert len(chunks) >= 1
        assert all(isinstance(c, DocumentChunk) for c in chunks)

    def test_chunk_ids_are_sequential(self):
        text = " ".join(["sentence number " + str(i) + "." for i in range(50)])
        chunks = chunk_text(text, source_file="test.md", doc_id="doc-001")
        for i, chunk in enumerate(chunks):
            assert chunk.chunk_index == i
            assert chunk.id == f"doc-001-chunk-{i:03d}"

    def test_source_file_stored(self):
        text = "Some document text that is long enough to be chunked properly."
        chunks = chunk_text(text, source_file="documents/test.md", doc_id="doc-001")
        for c in chunks:
            assert c.source_file == "documents/test.md"

    def test_short_text_produces_one_chunk(self):
        text = "Short document that is long enough to pass the minimum chunk length filter. It has two sentences."
        chunks = chunk_text(text, source_file="test.md", doc_id="doc-001")
        assert len(chunks) == 1

    def test_empty_text_produces_no_chunks(self):
        chunks = chunk_text("", source_file="test.md", doc_id="doc-001")
        assert chunks == []

    def test_min_length_filter(self):
        text = "Hi."
        chunks = chunk_text(text, source_file="test.md", doc_id="doc-001", min_length=50)
        assert chunks == []


class TestLoadDocuments:
    def test_loads_markdown_files(self, tmp_path):
        (tmp_path / "doc1.md").write_text(
            "# Document 1\n\nThis is a sufficient amount of content for document one to form a chunk.",
            encoding="utf-8",
        )
        (tmp_path / "doc2.md").write_text(
            "# Document 2\n\nThis is a sufficient amount of content for document two to form a chunk.",
            encoding="utf-8",
        )
        chunks = load_documents(tmp_path)
        assert len(chunks) >= 2

    def test_ignores_unsupported_files(self, tmp_path):
        (tmp_path / "doc.md").write_text("Valid markdown document with enough text.", encoding="utf-8")
        (tmp_path / "data.csv").write_text("a,b,c", encoding="utf-8")
        chunks = load_documents(tmp_path)
        source_files = [c.source_file for c in chunks]
        assert not any("data.csv" in f for f in source_files)

    def test_missing_directory_returns_empty(self):
        chunks = load_documents(Path("/nonexistent/path/to/docs"))
        assert chunks == []

    def test_chunk_ids_unique_across_files(self, tmp_path):
        for i in range(3):
            (tmp_path / f"doc{i}.md").write_text(
                f"# Document {i}\n\nThis is a test document number {i} with enough content to form a chunk.",
                encoding="utf-8",
            )
        chunks = load_documents(tmp_path)
        ids = [c.id for c in chunks]
        assert len(ids) == len(set(ids)), "Chunk IDs must be unique"
