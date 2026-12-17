"""Leitura de textos de vagas e currículos (.txt, .md, .pdf) e de CSVs de vagas."""
from __future__ import annotations

import csv
import html
import io
import re
import sys
from pathlib import Path

ENCODINGS = ("utf-8-sig", "cp1252")
TAG_RE = re.compile(r"<[^>]+>")
SPACE_RE = re.compile(r"[ \t ]+")


def decode_bytes(raw: bytes) -> tuple[str, str]:
    """Decodifica tentando UTF-8 (com BOM) e depois cp1252. Devolve (texto, encoding)."""
    for enc in ENCODINGS:
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace"), "utf-8 (com substituições)"


def clean_text(s: str | None) -> str:
    """Remove HTML/entidades comuns em descrições de vagas e normaliza espaços."""
    if not s:
        return ""
    s = html.unescape(s)
    s = re.sub(r"(?i)<\s*(br|/p|/li|/div|/h\d)\s*/?>", "\n", s)   # quebras de bloco viram \n
    s = re.sub(r"(?i)<\s*li[^>]*>", "\n- ", s)
    s = TAG_RE.sub(" ", s)
    s = SPACE_RE.sub(" ", s)
    return re.sub(r"\n\s*\n+", "\n", s).strip()


def read_document(path: str | Path) -> str:
    """Lê .txt/.md (e .pdf se `pypdf` estiver instalado)."""
    p = Path(path)
    if p.suffix.lower() == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError as e:
            raise RuntimeError("Para ler PDF: uv sync --extra pdf  (ou pip install pypdf)") from e
        return "\n".join((pg.extract_text() or "") for pg in PdfReader(str(p)).pages)
    return decode_bytes(p.read_bytes())[0]


def read_csv_rows(path: str | Path, sep: str | None = None,
                  encoding: str | None = None) -> tuple[list[dict[str, str]], dict]:
    """Lê um CSV de vagas detectando separador (`,` `;` tab `|`) e encoding.

    Devolve (linhas, meta) com meta = {"sep", "encoding", "columns"}.
    """
    raw = Path(path).read_bytes()
    if encoding:
        text, enc = raw.decode(encoding), encoding
    else:
        text, enc = decode_bytes(raw)

    if sep is None:
        sample = text[:65536]
        try:
            sep = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
        except csv.Error:
            first = sample.splitlines()[0] if sample else ""
            sep = max(",;\t|", key=first.count)

    csv.field_size_limit(min(sys.maxsize, 2**31 - 1))
    reader = csv.DictReader(io.StringIO(text, newline=""), delimiter=sep)
    rows = [{(k or "").strip(): (v or "") for k, v in r.items()} for r in reader]
    return rows, {"sep": sep, "encoding": enc, "columns": [c.strip() for c in (reader.fieldnames or [])]}
