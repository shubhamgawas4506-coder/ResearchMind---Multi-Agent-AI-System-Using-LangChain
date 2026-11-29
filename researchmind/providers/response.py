class InvalidModelResponse(ValueError):
    pass


class TruncatedModelResponse(InvalidModelResponse):
    pass


def extract_text(response):

    metadata = getattr(
        response, "response_metadata", {}
    ) or {}

    finish_reason = metadata.get("finish_reason")

    if finish_reason in ("length", "max_tokens"):
        raise TruncatedModelResponse(
            "Model output token limit reached"
        )

    content = getattr(response, "content", None)

    if isinstance(content, str):
        text = content.strip()

    elif isinstance(content, list):

        parts = []

        for item in content:

            if isinstance(item, str):
                parts.append(item)

            elif isinstance(item, dict):
                if item.get("type") in ("text", "output_text"):
                    value = item.get("text")

                    if isinstance(value, str):
                        parts.append(value)

        text = "\n".join(parts).strip()

    else:
        raise InvalidModelResponse(
            "Unsupported response content format"
        )

    if not text:
        raise InvalidModelResponse(
            "Model returned no visible text"
        )

    return text
