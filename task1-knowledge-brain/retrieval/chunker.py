"""Cut long article text into small overlapping pieces so search finds the right paragraph."""


def chunk_text(text: str, size: int = 180, overlap: int = 30) -> list[str]:
    """Split text into chunks of about `size` words. Neighbours share `overlap` words."""
    words = text.split()
    chunks = []
    start = 0
    while start < len(words):
        chunks.append(" ".join(words[start:start + size]))
        if start + size >= len(words):
            break
        start += size - overlap
    return chunks
