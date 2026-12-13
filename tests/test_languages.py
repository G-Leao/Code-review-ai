import pytest
from fastapi.testclient import TestClient

from app.analyzers import ai
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def no_real_ai(monkeypatch):
    monkeypatch.setattr(ai, "is_configured", lambda: False)


def titles(payload):
    response = client.post("/reviews", json=payload)
    assert response.status_code == 200
    return " | ".join(f["title"] for f in response.json()["findings"])


@pytest.mark.parametrize("language, code, expected", [
    ("html", '<img src="a.png">', "Imagem sem alt"),
    ("css", "a { color: red !important; }", "!important"),
    ("javascript", "var a = 1;", "Uso de var"),
])
def test_language(language, code, expected):
    assert expected in titles({"language": language, "code": code})


def test_frontend_integration():
    found = titles({"language": "frontend", "files": {
        "html": '<div id="a"></div>',
        "css": ".sumiu { color: red; }",
        "javascript": "document.getElementById('b');"}})
    assert ".sumiu" in found and "#b" in found
