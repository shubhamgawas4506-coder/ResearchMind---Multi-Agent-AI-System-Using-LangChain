import pytest
from types import SimpleNamespace

from researchmind.providers.response import (
    extract_text,
    InvalidModelResponse,
    TruncatedModelResponse
)


def test_plain_text_response():

    response = SimpleNamespace(
        content=" Research completed ",
        response_metadata={"finish_reason": "stop"}
    )

    assert extract_text(response) == "Research completed"


def test_structured_response():

    response = SimpleNamespace(
        content=[
            {"type": "reasoning", "text": "Internal reasoning"},
            {"type": "text", "text": "Final answer"}
        ],
        response_metadata={"finish_reason": "stop"}
    )

    assert extract_text(response) == "Final answer"


def test_empty_response():

    response = SimpleNamespace(
        content="",
        response_metadata={}
    )

    with pytest.raises(InvalidModelResponse):
        extract_text(response)


def test_truncated_response():

    response = SimpleNamespace(
        content="Incomplete answer",
        response_metadata={"finish_reason": "length"}
    )

    with pytest.raises(TruncatedModelResponse):
        extract_text(response)


def test_invalid_content():

    response = SimpleNamespace(
        content=None,
        response_metadata={}
    )

    with pytest.raises(InvalidModelResponse):
        extract_text(response)
