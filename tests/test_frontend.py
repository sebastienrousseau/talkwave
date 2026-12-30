"""Tests for Issue #2: chat frontend usability, AJAX, download, and i18n."""

import csv
import io
import json
from typing import Any

import pytest

from talkwave import frontend


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setitem(frontend.app.config, "TESTING", True)
    return frontend.app.test_client()


def test_get_includes_accessibility_history_scroll_and_output_selector(
    client: Any,
) -> None:
    page = client.get("/")
    html = page.data.decode("utf-8")

    assert page.status_code == 200
    assert html.lstrip().startswith("<!DOCTYPE html>")
    assert '<html lang="en"' in html
    assert 'id="chat-history"' in html
    assert 'role="log"' in html
    assert 'aria-live="polite"' in html
    assert "overflow-y: auto" in html
    assert 'name="output_format"' in html
    for fmt in ("json", "txt", "md", "csv"):
        assert f'value="{fmt}"' in html
    assert html.count('id="prompt"') == 1


def test_post_html_displays_user_id_and_timestamp(
    client: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(frontend, "main", lambda *args: "Hello from TalkWave.")

    page = client.post(
        "/",
        data={
            "prompt": "Hi there",
            "user_id": "alice",
            "output_format": "txt",
        },
    )
    html = page.data.decode("utf-8")

    assert page.status_code == 200
    assert "alice" in html
    assert "Hi there" in html
    assert "Hello from TalkWave." in html
    assert "<time " in html


@pytest.mark.parametrize(
    "headers",
    [
        {"X-Requested-With": "XMLHttpRequest", "Accept": "application/json"},
        {"Accept": "application/json"},
    ],
)
def test_ajax_post_returns_json_payload(
    client: Any, monkeypatch: pytest.MonkeyPatch, headers: dict[str, str]
) -> None:
    monkeypatch.setattr(frontend, "main", lambda *args: "Async reply")

    resp = client.post(
        "/",
        data={
            "prompt": "Ping",
            "user_id": "bob",
            "output_format": "markdown",
        },
        headers=headers,
    )

    assert resp.status_code == 200
    assert resp.is_json
    data = resp.get_json()
    assert data["prompt"] == "Ping"
    assert data["response"] == "Async reply"
    assert data["user_id"] == "bob"
    assert data["output_format"] == "markdown"
    assert data["timestamp"]


def test_ajax_post_returns_error_when_main_returns_none(
    client: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(frontend, "main", lambda *args: None)

    resp = client.post(
        "/",
        data={"prompt": "Ping", "user_id": "bob"},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )

    assert resp.status_code == 502
    data = resp.get_json()
    assert data["response"] is None
    assert data["error"]


@pytest.mark.parametrize(
    ("output_format", "expected_ext"),
    [
        ("json", "json"),
        ("txt", "txt"),
        ("text", "txt"),
        ("md", "md"),
        ("markdown", "md"),
        ("csv", "csv"),
        ("html", "html"),
        ("yaml", "yaml"),
    ],
)
def test_download_formats_response_for_each_supported_format(
    client: Any, output_format: str, expected_ext: str
) -> None:
    resp = client.post(
        "/download",
        data={
            "prompt": "How, now?",
            "response": "All <good>!",
            "user_id": "carol",
            "timestamp": "2026-12-30T10:00:00Z",
            "output_format": output_format,
        },
    )

    assert resp.status_code == 200
    disposition = resp.headers.get("Content-Disposition", "")
    assert "attachment" in disposition
    assert f".{expected_ext}" in disposition

    body = resp.data.decode("utf-8")
    if expected_ext == "json":
        parsed = json.loads(body)
        assert parsed["user_id"] == "carol"
        assert parsed["prompt"] == "How, now?"
        assert parsed["response"] == "All <good>!"
        assert parsed["timestamp"] == "2026-12-30T10:00:00Z"
    elif expected_ext == "csv":
        rows = list(csv.reader(io.StringIO(body)))
        assert rows[0] == ["timestamp", "user_id", "prompt", "response"]
        assert rows[1] == ["2026-12-30T10:00:00Z", "carol", "How, now?", "All <good>!"]
    elif expected_ext == "md":
        assert "carol" in body
        assert "How, now?" in body
        assert "All <good>!" in body
    elif expected_ext == "html":
        assert "<!DOCTYPE html>" in body
        assert "All &lt;good&gt;!" in body
    else:
        assert "carol" in body
        assert "How, now?" in body
        assert "All <good>!" in body


def test_download_rejects_unknown_format(client: Any) -> None:
    resp = client.post(
        "/download",
        data={
            "prompt": "Hi",
            "response": "Hello",
            "user_id": "carol",
            "timestamp": "2026-12-30T10:00:00Z",
            "output_format": "../../etc/passwd",
        },
    )

    assert resp.status_code == 400


def test_localization_switches_language_and_falls_back(client: Any) -> None:
    fr_page = client.get("/?lang=fr")
    fr_html = fr_page.data.decode("utf-8")
    assert fr_page.status_code == 200
    assert '<html lang="fr"' in fr_html
    assert "Envoyer" in fr_html or "Générer la réponse" in fr_html

    fallback_page = client.get("/?lang=xx")
    assert fallback_page.status_code == 200
    assert '<html lang="en"' in fallback_page.data.decode("utf-8")
