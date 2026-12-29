from docengine.domain.correlative import (
    build_correlative,
    is_valid,
    next_sequence,
    parse_correlative,
)


def test_correlative_format_and_parse():
    value = build_correlative("REC", 2026, 1)
    assert value == "REC-2026-0001"
    assert parse_correlative(value) == {"prefix": "REC", "year": 2026, "sequence": 1}
    assert is_valid(value)


def test_next_sequence_and_invalid_values():
    assert next_sequence(None) == 1
    assert next_sequence("REC-2026-0009") == 10
    assert next_sequence("not-a-correlative") == 1
    assert not is_valid("REC-26-0001")
