"""Layout/heading-aware Markdown chunker preserving section hierarchy and metadata."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    title: str
    section: str
    content: str
    source_path: str
    tags: list[str] = field(default_factory=list)

    @property
    def retrieval_text(self) -> str:
        header = f"{self.title} - {self.section}" if self.section else self.title
        return f"{header}\n{self.content}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "doc_id": self.doc_id,
            "title": self.title,
            "section": self.section,
            "content": self.content,
            "source_path": self.source_path,
            "tags": self.tags,
        }


def _split_long_text(text: str, max_chars: int, overlap_chars: int) -> list[str]:
    text = text.strip()
    if len(text) <= max_chars:
        return [text] if text else []

    # Prefer splitting on blank lines or list/code boundaries to keep paragraphs intact
    paragraphs = re.split(r"\n{2,}", text)
    chunks: list[str] = []
    cur = ""
    for para in paragraphs:
        p = para.strip()
        if not p:
            continue
        if len(cur) + len(p) + 2 <= max_chars:
            cur = f"{cur}\n\n{p}" if cur else p
        else:
            if cur:
                chunks.append(cur)
                tail = cur[-overlap_chars:] if overlap_chars > 0 else ""
                cur = f"{tail}\n{p}" if tail and len(tail) + len(p) + 1 <= max_chars else p
            else:
                # Hard slice oversized single paragraph
                step = max(max_chars - overlap_chars, 64)
                for start in range(0, len(p), step):
                    piece = p[start : start + max_chars].strip()
                    if piece:
                        chunks.append(piece)
                cur = ""
    if cur:
        chunks.append(cur)
    return chunks


def chunk_markdown(
    text: str,
    doc_id: str,
    source_path: str = "",
    max_chars: int = 520,
    overlap_chars: int = 80,
) -> list[Chunk]:
    lines = text.splitlines()
    title = doc_id
    tags: list[str] = []
    body_start = 0

    # Parse simple frontmatter-style metadata if present
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                body_start = i + 1
                break
            kv = lines[i].split(":", 1)
            if len(kv) == 2:
                k, v = kv[0].strip().lower(), kv[1].strip()
                if k == "title":
                    title = v
                elif k == "tags":
                    tags = [t.strip() for t in v.strip("[]").split(",") if t.strip()]

    sections: list[tuple[str, list[str]]] = []
    cur_section = "概述"
    cur_lines: list[str] = []

    for line in lines[body_start:]:
        h1 = re.match(r"^#\s+(.+)$", line)
        h23 = re.match(r"^#{2,3}\s+(.+)$", line)
        if h1 and title == doc_id:
            title = h1.group(1).strip()
            continue
        if h23:
            if cur_lines and "".join(cur_lines).strip():
                sections.append((cur_section, cur_lines))
            cur_section = h23.group(1).strip()
            cur_lines = []
        else:
            cur_lines.append(line)

    if cur_lines and "".join(cur_lines).strip():
        sections.append((cur_section, cur_lines))

    results: list[Chunk] = []
    idx = 0
    for sec_name, sec_lines in sections:
        sec_text = "\n".join(sec_lines).strip()
        for piece in _split_long_text(sec_text, max_chars=max_chars, overlap_chars=overlap_chars):
            idx += 1
            results.append(
                Chunk(
                    chunk_id=f"{doc_id}::c{idx:03d}",
                    doc_id=doc_id,
                    title=title,
                    section=sec_name,
                    content=piece,
                    source_path=source_path,
                    tags=tags,
                )
            )
    return results


def load_corpus_chunks(
    corpus_dir: Path, max_chars: int = 520, overlap_chars: int = 80
) -> list[Chunk]:
    chunks: list[Chunk] = []
    for path in sorted(corpus_dir.glob("*.md")):
        doc_id = path.stem
        text = path.read_text(encoding="utf-8")
        chunks.extend(
            chunk_markdown(
                text=text,
                doc_id=doc_id,
                source_path=str(path),
                max_chars=max_chars,
                overlap_chars=overlap_chars,
            )
        )
    return chunks
