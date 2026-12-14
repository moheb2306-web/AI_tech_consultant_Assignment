from retrieval.chunker import chunk_text


def test_chunks_overlap():
    words = [f"w{i}" for i in range(400)]
    chunks = chunk_text(" ".join(words), size=180, overlap=30)
    assert len(chunks) >= 2
    assert len(chunks[0].split()) == 180
    assert chunks[0].split()[-30:] == chunks[1].split()[:30]


def test_empty_text():
    assert chunk_text("") == []
