def chunk_text(text, size=180, overlap=35):

    if size <= 0 or overlap < 0 or overlap >= size:
        raise ValueError("Invalid chunk configuration")

    words = text.split()
    chunks = []
    step = size - overlap

    for start in range(0, len(words), step):

        chunk = words[start:start + size]

        if not chunk:
            break

        chunks.append(" ".join(chunk))

        if start + size >= len(words):
            break

    return chunks
