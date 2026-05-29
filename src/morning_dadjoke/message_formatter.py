"""Format a joke into the final Meshtastic message body."""

from __future__ import annotations


def format_message(joke: str, prefix: str = "Good morning!") -> str:
    """Combine ``prefix`` and ``joke`` into the broadcast string.

    The original shell-script ancestor used ``Good morning! <joke>``. We keep
    the same shape so anyone migrating from a bash version gets identical
    mesh output.
    Empty prefix → bare joke (no leading space).
    """
    joke = joke.strip()
    if not joke:
        raise ValueError("joke is empty")
    if not prefix:
        return joke
    return f"{prefix.rstrip()} {joke}"


def message_byte_length(message: str) -> int:
    """UTF-8 byte length of the message. Meshtastic limits are in bytes."""
    return len(message.encode("utf-8"))
