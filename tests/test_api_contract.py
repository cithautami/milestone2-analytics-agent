"""Uji bentuk kontrak API, follow-up history, error aman, dan persistence."""

import src.api as api
from src.agent_service import AgentServiceError

from conftest import TOKEN_A, auth


def test_alur_lengkap_dan_bentuk_respons(client, fake_agent):
    r = client.post("/api/v1/conversations", json={}, headers=auth(TOKEN_A))
    assert r.status_code == 201
    conv = r.json()
    assert set(conv) == {"id", "title", "updated_at"}

    r = client.post(
        f"/api/v1/conversations/{conv['id']}/messages",
        json={"content": "Berapa jumlah kiriman pada Agustus 2026?"},
        headers=auth(TOKEN_A),
    )
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"conversation_id", "answer", "data_basis", "outcome"}
    assert body["outcome"] in {"answered", "clarify", "refused", "no_data"}

    detail = client.get(f"/api/v1/conversations/{conv['id']}", headers=auth(TOKEN_A)).json()
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant"]
    assert all(m["created_at"].endswith("+00:00") for m in detail["messages"])

    listing = client.get("/api/v1/conversations", headers=auth(TOKEN_A)).json()
    assert listing["conversations"][0]["title"].startswith("Berapa jumlah kiriman")


def test_follow_up_mengirim_riwayat_percakapan_yang_sama(client, fake_agent):
    cid = client.post("/api/v1/conversations", json={}, headers=auth(TOKEN_A)).json()["id"]
    lain = client.post("/api/v1/conversations", json={}, headers=auth(TOKEN_A)).json()["id"]
    client.post(f"/api/v1/conversations/{lain}/messages", json={"content": "Topik lain"}, headers=auth(TOKEN_A))

    client.post(f"/api/v1/conversations/{cid}/messages", json={"content": "Tren Bandung per minggu?"}, headers=auth(TOKEN_A))
    client.post(f"/api/v1/conversations/{cid}/messages", json={"content": "Bagaimana dibanding minggu sebelumnya?"}, headers=auth(TOKEN_A))

    riwayat = fake_agent[-1]
    isi = [m["content"] for m in riwayat]
    assert isi[0] == "Tren Bandung per minggu?"
    assert isi[-1] == "Bagaimana dibanding minggu sebelumnya?"
    assert "Topik lain" not in isi  # tidak tercampur percakapan lain


def test_riwayat_ke_model_dibatasi(client, fake_agent):
    cid = client.post("/api/v1/conversations", json={}, headers=auth(TOKEN_A)).json()["id"]
    for i in range(15):
        client.post(f"/api/v1/conversations/{cid}/messages", json={"content": f"Pesan {i}"}, headers=auth(TOKEN_A))
    # 20 pesan riwayat terakhir + 1 pesan baru
    assert len(fake_agent[-1]) <= 21


def test_pesan_terlalu_panjang_422_aman(client):
    cid = client.post("/api/v1/conversations", json={}, headers=auth(TOKEN_A)).json()["id"]
    r = client.post(f"/api/v1/conversations/{cid}/messages", json={"content": "x" * 2001}, headers=auth(TOKEN_A))
    assert r.status_code == 422
    assert set(r.json()) == {"detail"}
    assert isinstance(r.json()["detail"], str)


def test_pesan_kosong_ditolak(client):
    cid = client.post("/api/v1/conversations", json={}, headers=auth(TOKEN_A)).json()["id"]
    r = client.post(f"/api/v1/conversations/{cid}/messages", json={"content": "   "}, headers=auth(TOKEN_A))
    assert r.status_code == 400


def test_agent_gagal_503_aman_dan_tidak_menyimpan(client, monkeypatch):
    async def _gagal(messages):
        raise AgentServiceError("detail internal postgresql://rahasia")

    monkeypatch.setattr(api, "answer_question", _gagal)
    cid = client.post("/api/v1/conversations", json={}, headers=auth(TOKEN_A)).json()["id"]
    r = client.post(f"/api/v1/conversations/{cid}/messages", json={"content": "Halo"}, headers=auth(TOKEN_A))
    assert r.status_code == 503
    assert "postgresql" not in r.text and "rahasia" not in r.text
    detail = client.get(f"/api/v1/conversations/{cid}", headers=auth(TOKEN_A)).json()
    assert detail["messages"] == []


def test_percakapan_bertahan_setelah_api_restart(sqlite_path, fake_agent):
    from fastapi.testclient import TestClient

    with TestClient(api.app) as c1:
        cid = c1.post("/api/v1/conversations", json={}, headers=auth(TOKEN_A)).json()["id"]
        c1.post(f"/api/v1/conversations/{cid}/messages", json={"content": "Simpan aku"}, headers=auth(TOKEN_A))

    # "Restart": lifespan baru, file SQLite yang sama
    with TestClient(api.app) as c2:
        detail = c2.get(f"/api/v1/conversations/{cid}", headers=auth(TOKEN_A)).json()
        assert detail["messages"][0]["content"] == "Simpan aku"
    assert sqlite_path.exists()
