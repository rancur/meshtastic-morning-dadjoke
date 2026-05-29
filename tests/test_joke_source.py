"""Joke source tests — API, local pool, fallback, byte-budget."""

from __future__ import annotations

import random

import pytest
import requests_mock

from morning_dadjoke.joke_source import (
    BUILTIN_FALLBACK_JOKES,
    IcanhazdadjokeSource,
    LocalPoolSource,
    UnknownJokeSourceError,
    fits_in_message,
    make_sources,
)

# ---- icanhazdadjoke -------------------------------------------------------


def test_icanhazdadjoke_fetches_plain_text(wired_config):
    with requests_mock.Mocker() as m:
        m.get(
            "https://icanhazdadjoke.com/",
            text="I'm reading a book about anti-gravity. It's impossible to put down.",
        )
        src = IcanhazdadjokeSource(wired_config)
        joke = src.fetch()
    assert joke is not None
    assert "anti-gravity" in joke


def test_icanhazdadjoke_sends_accept_text_plain_header(wired_config):
    with requests_mock.Mocker() as m:
        m.get("https://icanhazdadjoke.com/", text="What's brown and sticky? A stick.")
        IcanhazdadjokeSource(wired_config).fetch()
        assert m.last_request.headers["Accept"] == "text/plain"
        # API maintainer asks consumers to identify themselves — make sure we do.
        assert "morning-dadjoke" in m.last_request.headers["User-Agent"]


def test_icanhazdadjoke_returns_none_on_500(wired_config):
    with requests_mock.Mocker() as m:
        m.get("https://icanhazdadjoke.com/", status_code=500)
        assert IcanhazdadjokeSource(wired_config).fetch() is None


def test_icanhazdadjoke_returns_none_on_empty_body(wired_config):
    with requests_mock.Mocker() as m:
        m.get("https://icanhazdadjoke.com/", text="")
        assert IcanhazdadjokeSource(wired_config).fetch() is None


def test_icanhazdadjoke_returns_none_on_network_error(wired_config):
    import requests as _r

    with requests_mock.Mocker() as m:
        m.get("https://icanhazdadjoke.com/", exc=_r.exceptions.ConnectionError("boom"))
        assert IcanhazdadjokeSource(wired_config).fetch() is None


# ---- local pool -----------------------------------------------------------


def test_local_pool_loads_yaml_file(wired_config, local_pool_yaml):
    wired_config.joke.local_pool_path = str(local_pool_yaml)
    src = LocalPoolSource(wired_config, rng=random.Random(0))
    joke = src.fetch()
    assert joke is not None
    assert "slide" in joke or "meowtain" in joke or "two-tired" in joke


def test_local_pool_picks_deterministically_with_seed(wired_config, local_pool_yaml):
    wired_config.joke.local_pool_path = str(local_pool_yaml)
    a = LocalPoolSource(wired_config, rng=random.Random(42)).fetch()
    b = LocalPoolSource(wired_config, rng=random.Random(42)).fetch()
    assert a == b  # same seed -> same pick


def test_local_pool_falls_back_to_builtin_when_path_empty(wired_config):
    wired_config.joke.local_pool_path = ""
    src = LocalPoolSource(wired_config, rng=random.Random(7))
    joke = src.fetch()
    assert joke is not None
    assert joke in BUILTIN_FALLBACK_JOKES


def test_local_pool_falls_back_to_builtin_when_path_missing(wired_config, tmp_path):
    wired_config.joke.local_pool_path = str(tmp_path / "nope.yaml")
    joke = LocalPoolSource(wired_config, rng=random.Random(3)).fetch()
    assert joke in BUILTIN_FALLBACK_JOKES


def test_local_pool_falls_back_when_yaml_missing_jokes_key(wired_config, tmp_path):
    p = tmp_path / "bad.yaml"
    p.write_text("not_jokes:\n  - 1\n  - 2\n")
    wired_config.joke.local_pool_path = str(p)
    joke = LocalPoolSource(wired_config, rng=random.Random(0)).fetch()
    assert joke in BUILTIN_FALLBACK_JOKES


def test_local_pool_falls_back_on_malformed_yaml(wired_config, tmp_path):
    p = tmp_path / "broken.yaml"
    p.write_text(": : : not yaml")
    wired_config.joke.local_pool_path = str(p)
    joke = LocalPoolSource(wired_config, rng=random.Random(0)).fetch()
    # Either fallback to built-in, OR returns None — both acceptable, just not crash.
    assert joke is None or joke in BUILTIN_FALLBACK_JOKES


def test_builtin_fallback_pool_is_nontrivial():
    assert len(BUILTIN_FALLBACK_JOKES) >= 25
    for j in BUILTIN_FALLBACK_JOKES:
        assert isinstance(j, str) and j.strip()


# ---- byte budget ----------------------------------------------------------


def test_fits_in_message_short_joke_fits():
    assert fits_in_message("Short joke.", "Good morning!", 220)


def test_fits_in_message_overlong_joke_does_not_fit():
    long_joke = "x" * 500
    assert not fits_in_message(long_joke, "Good morning!", 220)


def test_fits_in_message_counts_utf8_bytes_not_characters():
    # "—" (em-dash) is 3 UTF-8 bytes
    em = "—" * 100  # 300 bytes
    assert not fits_in_message(em, "Hi", 220)


def test_fits_in_message_with_empty_prefix():
    joke = "x" * 100
    assert fits_in_message(joke, "", 100)
    assert not fits_in_message(joke, "", 99)


# ---- make_sources / registry ----------------------------------------------


def test_make_sources_returns_in_configured_order(wired_config):
    wired_config.joke.sources = ["local_pool", "icanhazdadjoke"]
    out = make_sources(wired_config)
    assert [s.name for s in out] == ["local_pool", "icanhazdadjoke"]


def test_make_sources_raises_on_unknown_source(wired_config):
    wired_config.joke.sources = ["totally-fake-source"]
    with pytest.raises(UnknownJokeSourceError):
        make_sources(wired_config)


def test_make_sources_raises_on_empty_list(wired_config):
    wired_config.joke.sources = []
    with pytest.raises(UnknownJokeSourceError):
        make_sources(wired_config)
