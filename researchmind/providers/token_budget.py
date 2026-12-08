"""Conservative application-side token reservations."""

import json


def estimate_tokens(messages, max_output_tokens):
    if type(max_output_tokens) is not int or max_output_tokens <= 0:
        raise ValueError("Invalid output token allowance")

    # UTF-8 byte length plus message framing allowance.
    # Conservative approximation, not an exact tokenizer.
    encoded = json.dumps(
        messages,
        ensure_ascii=False,
        separators=(",", ":")
    ).encode("utf-8")

    return (
        len(encoded)
        + 128
        + 32 * len(messages)
        + max_output_tokens
    )


async def reserve_generation(
    admission, provider, messages, max_output_tokens
):
    if admission is None:
        return None

    # Preserve compatibility with existing admission adapters.
    if hasattr(admission, "admit_tokens"):
        return await admission.admit_tokens(
            provider,
            estimate_tokens(messages, max_output_tokens)
        )

    return await admission.admit(provider)
