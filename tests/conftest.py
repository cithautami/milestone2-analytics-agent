"""Fixture bersama.

Env diset SEBELUM modul src diimport, sehingga tes tidak pernah memakai
.env asli (tidak menyentuh Neon produksi atau OpenAI).

Tes integrasi Gold berjalan bila GOLD_TEST_DATABASE_URL diisi
(Postgres lokal berisi CSV data/ atau URL Neon role analytics_reader).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

TOKEN_A = "test-token-user-a-0123456789"
TOKEN_B = "test-token-user-b-9876543210"

os.environ["DEMO_TOKEN_A"] = TOKEN_A
os.environ["DEMO_TOKEN_B"] = TOKEN_B
os.environ["OPENAI_API_KEY"] = "test-key-bukan-asli"
os.environ["OPENAI_MODEL"] = "test-model"
os.environ["SQLITE_PATH"] = str(ROOT / ".pytest_cache" / "default.sqlite3")
GOLD_TEST_URL = os.environ.get("GOLD_TEST_DATABASE_URL", "").strip()
# Default: alamat yang pasti tidak bisa dihubungi (tidak pernah ke Neon asli)
os.environ["GOLD_DATABASE_URL"] = GOLD_TEST_URL or "postgresql://invalid@127.0.0.1:1/none"

requires_gold = pytest.mark.skipif(
    not GOLD_TEST_URL, reason="GOLD_TEST_DATABASE_URL tidak diisi"
)


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def sqlite_path(tmp_path, monkeypatch):
    path = tmp_path / "conversations.sqlite3"
    monkeypatch.setenv("SQLITE_PATH", str(path))
    return path


@pytest.fixture
def fake_agent(monkeypatch):
    """Ganti answer_question di API dengan agent palsu yang mencatat panggilan."""
    calls: list[list[dict]] = []

    async def _fake(messages):
        calls.append(messages)
        return {
            "answer": f"Jawaban palsu untuk: {messages[-1]['content']}",
            "outcome": "answered",
            "data_basis": "gold.shipment_fact; periode uji",
        }

    import src.api as api

    monkeypatch.setattr(api, "answer_question", _fake)
    return calls


@pytest.fixture
def client(sqlite_path, fake_agent):
    from fastapi.testclient import TestClient

    from src.api import app

    with TestClient(app) as c:
        yield c
