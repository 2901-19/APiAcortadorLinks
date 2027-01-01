import re

import pytest

from app import service


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com",
        "https://example.com/path?q=1#frag",
        "https://example.com/" + "a" * (2048 - len("https://example.com/")),
    ],
)
def test_validate_url_accepts(url):
    assert service.validate_url(url) == url


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/file",
        "javascript:alert(1)",
        "not a url",
        "",
        "http://",
        " http://example.com",
        "http://example.com ",
        "http://example.com/a\nb",
        "http://example.com/a\r\nX-Injected: 1",
        "http://user@",
        "http://:80",
        "https://example.com/" + "a" * (2049 - len("https://example.com/")),
    ],
)
def test_validate_url_rejects(url):
    with pytest.raises(ValueError):
        service.validate_url(url)


def test_generate_code_is_7_base62_chars():
    codes = {service.generate_code() for _ in range(50)}
    assert all(re.fullmatch(r"[a-zA-Z0-9]{7}", code) for code in codes)
    assert len(codes) > 1


def test_create_link_retries_on_code_collision(db_session, monkeypatch):
    monkeypatch.setattr(service, "generate_code", lambda: "AAAAAAA")
    service.create_link(db_session, "https://example.com/first")

    codes = iter(["AAAAAAA", "BBBBBBB"])
    monkeypatch.setattr(service, "generate_code", lambda: next(codes))
    link = service.create_link(db_session, "https://example.com/second")

    assert link.code == "BBBBBBB"


def test_create_link_gives_up_after_three_collisions(db_session, monkeypatch):
    monkeypatch.setattr(service, "generate_code", lambda: "AAAAAAA")
    service.create_link(db_session, "https://example.com/first")

    with pytest.raises(RuntimeError):
        service.create_link(db_session, "https://example.com/second")
