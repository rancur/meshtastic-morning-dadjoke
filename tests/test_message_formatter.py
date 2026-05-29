"""Message formatter tests."""

from __future__ import annotations

import pytest

from morning_dadjoke.message_formatter import format_message, message_byte_length


def test_format_message_with_default_prefix():
    assert format_message("Why? Because.") == "Good morning! Why? Because."


def test_format_message_with_custom_prefix():
    assert format_message("Joke.", "Howdy!") == "Howdy! Joke."


def test_format_message_with_empty_prefix():
    assert format_message("Bare joke.", "") == "Bare joke."


def test_format_message_strips_joke_whitespace():
    assert format_message("  padded.  ", "Hi!") == "Hi! padded."


def test_format_message_rejects_empty_joke():
    with pytest.raises(ValueError):
        format_message("   ", "Good morning!")


def test_message_byte_length_counts_utf8():
    assert message_byte_length("hi") == 2
    assert message_byte_length("Good morning! ☀️") == len("Good morning! ☀️".encode())


def test_message_byte_length_em_dash_is_three_bytes_each():
    assert message_byte_length("—") == 3
