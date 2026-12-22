"""Text extraction and overlapping chunking for operational runbooks."""

from __future__ import annotations

import re


def normalize_text(text: str) -> str:
    """Collapse excessive whitespace while preserving paragraph boundaries."""
    cleaned = text.replace("\r\n", "\n").strip()
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned


def chunk_text(text: str, *, chunk_size: int = 500, overlap: int = 80) -> list[str]:
    """Split normalized text into overlapping character-bounded chunks on word boundaries."""
    normalized = normalize_text(text)
    if not normalized:
        return []
    if len(normalized) <= chunk_size:
        return [normalized]

    chunks: list[str] = []
    start = 0
    while start < len(normalized):
        end = min(len(normalized), start + chunk_size)
        if end < len(normalized):
            # Try to break cleanly at a newline or space
            split_at = normalized.rfind("\n", start, end)
            if split_at <= start + chunk_size // 2:
                split_at = normalized.rfind(" ", start, end)
            if split_at > start + chunk_size // 3:
                end = split_at
        piece = normalized[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(normalized):
            break
        start = max(start + 1, end - overlap)
    return chunks
