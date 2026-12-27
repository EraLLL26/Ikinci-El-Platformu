from pathlib import Path

import pytest
from flask import Flask
from flask.testing import FlaskClient

from app import create_app


@pytest.fixture()
def app(tmp_path: Path) -> Flask:
    """Her test için geçici ve temiz bir veritabanıyla uygulama açar."""
    test_db = tmp_path / "test.sqlite3"
    return create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-anahtari",
            "DATABASE": str(test_db),
        }
    )


@pytest.fixture()
def client(app: Flask) -> FlaskClient:
    """Tarayıcı gibi istek atan test istemcisini döndürür."""
    return app.test_client()
