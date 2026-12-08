class InvalidModelResponse(ValueError):
    pass


class TruncatedModelResponse(InvalidModelResponse):
    pass


def visible_text(content):
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""

    parts = []
    for item in content:
        if isinstance(item, str):
            parts.append(item)
        elif isinstance(item, dict) and item.get("type") in ("text", "output_text"):
            value = item.get("text")
            if isinstance(value, str):
                parts.append(value)
    return "\n".join(parts)


def extract_text(response):
    metadata = getattr(response, "response_metadata", {}) or {}
    if metadata.get("finish_reason") in ("length", "max_tokens"):
        raise TruncatedModelResponse("Model output token limit reached")

    content = getattr(response, "content", None)
    if not isinstance(content, (list, str)):
        raise InvalidModelResponse("Unsupported response content format")
    text = visible_text(content).strip()
    if not text:
        raise InvalidModelResponse("Model returned no visible text")
    return text
