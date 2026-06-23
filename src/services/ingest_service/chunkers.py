"""Hybrid chunking (plan §8.3).

Two passes:
1. **Structural** — split on headings / numbered steps / list blocks so a
   "required documents" list or a step sequence stays intact.
2. **Semantic/size** — within each structural block, sub-split on a token cap
   with overlap so over-long sections divide where meaning shifts, not
   mid-sentence.

Each chunk carries metadata for precise district/service-filtered retrieval and
official-vs-community separation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_HEADING_RE = re.compile(r"^(#{1,6}\s+.+|[A-Z][A-Za-z0-9 ,'&/-]{3,60}:?\s*)$")
_NUMBERED_RE = re.compile(r"^\s*(\d+[.)]|[-*•])\s+")


@dataclass
class Chunk:
    text: str
    metadata: dict = field(default_factory=dict)


def _approx_tokens(text: str) -> int:
    # ~4 chars per token heuristic; avoids a tokenizer dependency at ingest time.
    return max(1, len(text) // 4)


def _structural_split(text: str) -> list[str]:
    lines = text.splitlines()
    blocks: list[str] = []
    current: list[str] = []

    def flush():
        if current:
            chunk = "\n".join(current).strip()
            if chunk:
                blocks.append(chunk)
            current.clear()

    in_list = False
    for line in lines:
        stripped = line.strip()
        is_heading = bool(_HEADING_RE.match(stripped)) and len(stripped) < 80
        is_list = bool(_NUMBERED_RE.match(line))
        if is_heading:
            flush()
            current.append(line)
        elif is_list:
            in_list = True
            current.append(line)
        elif not stripped and not in_list:
            flush()
        else:
            if in_list and not stripped:
                in_list = False
                flush()
            else:
                current.append(line)
    flush()
    return [b for b in blocks if b.strip()]


def _semantic_size_split(block: str, max_tokens: int, overlap_tokens: int) -> list[str]:
    if _approx_tokens(block) <= max_tokens:
        return [block]
    sentences = re.split(r"(?<=[.!?。])\s+", block)
    out: list[str] = []
    buf: list[str] = []
    buf_tokens = 0
    for sent in sentences:
        st = _approx_tokens(sent)
        if buf_tokens + st > max_tokens and buf:
            out.append(" ".join(buf).strip())
            # carry overlap
            overlap: list[str] = []
            ov_tokens = 0
            for s in reversed(buf):
                ov_tokens += _approx_tokens(s)
                overlap.insert(0, s)
                if ov_tokens >= overlap_tokens:
                    break
            buf = overlap
            buf_tokens = sum(_approx_tokens(s) for s in buf)
        buf.append(sent)
        buf_tokens += st
    if buf:
        out.append(" ".join(buf).strip())
    return [c for c in out if c.strip()]


def hybrid_chunk(
    text: str,
    base_metadata: dict | None = None,
    max_tokens: int = 512,
    overlap_tokens: int = 64,
) -> list[Chunk]:
    import uuid

    base_metadata = base_metadata or {}
    chunks: list[Chunk] = []
    for block_idx, block in enumerate(_structural_split(text)):
        # Use the first line as a section title hint if it looks like a heading.
        first_line = block.splitlines()[0].strip().lstrip("#").strip(": ").strip()
        section_title = first_line if len(first_line) < 80 else ""
        # Parent-child: every sub-split of a structural block shares a parent id
        # and retains the full parent text, so retrieval can expand a precise
        # child hit back to its full-context parent block.
        parent_id = str(uuid.uuid4())
        pieces = _semantic_size_split(block, max_tokens, overlap_tokens)
        for child_idx, piece in enumerate(pieces):
            md = dict(base_metadata)
            if section_title:
                md.setdefault("section_title", section_title)
            md["parent_id"] = parent_id
            md["block_index"] = block_idx
            md["child_index"] = child_idx
            if len(pieces) > 1:
                md["parent_text"] = block
            chunks.append(Chunk(text=piece, metadata=md))
    return chunks
