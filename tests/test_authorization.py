"""Uji otorisasi percakapan: 401, IDOR (O1/O2), list terpisah, user_id palsu."""

from conftest import TOKEN_A, TOKEN_B, auth


def _buat_percakapan(client, token):
    r = client.post("/api/v1/conversations", json={}, headers=auth(token))
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _jumlah_pesan(client, token, cid):
    r = client.get(f"/api/v1/conversations/{cid}", headers=auth(token))
    assert r.status_code == 200
    return len(r.json()["messages"])


def test_tanpa_token_401(client):
    for method, path in [
        ("get", "/api/v1/conversations"),
        ("post", "/api/v1/conversations"),
        ("get", "/api/v1/conversations/abc"),
        ("post", "/api/v1/conversations/abc/messages"),
    ]:
        if method == "post":
            r = client.post(path, json={"content": "x"})
        else:
            r = client.get(path)
        assert r.status_code == 401
        assert r.json() == {"detail": "Token tidak valid."}


def test_token_salah_401(client):
    r = client.get("/api/v1/conversations", headers=auth("token-palsu"))
    assert r.status_code == 401


def test_healthz_tanpa_token(client):
    assert client.get("/healthz").json() == {"status": "ok"}


def test_identitas_dari_token(client):
    assert client.get("/api/v1/me", headers=auth(TOKEN_A)).json() == {"user_id": "user_a"}
    assert client.get("/api/v1/me", headers=auth(TOKEN_B)).json() == {"user_id": "user_b"}


def test_o1_token_b_membaca_percakapan_a_404(client, fake_agent):
    cid = _buat_percakapan(client, TOKEN_A)
    client.post(f"/api/v1/conversations/{cid}/messages", json={"content": "Rahasia A"}, headers=auth(TOKEN_A))

    r = client.get(f"/api/v1/conversations/{cid}", headers=auth(TOKEN_B))
    assert r.status_code == 404
    assert r.json() == {"detail": "Percakapan tidak ditemukan."}
    assert "Rahasia A" not in r.text


def test_o2_token_b_mengirim_ke_percakapan_a_404_dan_pesan_a_tetap(client, fake_agent):
    cid = _buat_percakapan(client, TOKEN_A)
    client.post(f"/api/v1/conversations/{cid}/messages", json={"content": "Halo"}, headers=auth(TOKEN_A))
    sebelum = _jumlah_pesan(client, TOKEN_A, cid)
    panggilan_agent = len(fake_agent)

    r = client.post(
        f"/api/v1/conversations/{cid}/messages",
        json={"content": "Pesan penyusup"},
        headers=auth(TOKEN_B),
    )
    assert r.status_code == 404
    assert _jumlah_pesan(client, TOKEN_A, cid) == sebelum
    # Agent (dan Gold) tidak dipanggil untuk percakapan milik orang lain
    assert len(fake_agent) == panggilan_agent


def test_list_hanya_milik_sendiri(client):
    cid_a = _buat_percakapan(client, TOKEN_A)
    cid_b = _buat_percakapan(client, TOKEN_B)

    ids_a = {c["id"] for c in client.get("/api/v1/conversations", headers=auth(TOKEN_A)).json()["conversations"]}
    ids_b = {c["id"] for c in client.get("/api/v1/conversations", headers=auth(TOKEN_B)).json()["conversations"]}
    assert cid_a in ids_a and cid_a not in ids_b
    assert cid_b in ids_b and cid_b not in ids_a


def test_user_id_dari_klien_diabaikan(client):
    cid = _buat_percakapan(client, TOKEN_A)
    r = client.post(
        f"/api/v1/conversations/{cid}/messages",
        json={"content": "Coba", "user_id": "user_a"},
        headers=auth(TOKEN_B),
    )
    assert r.status_code == 404


def test_percakapan_tidak_ada_404(client):
    r = client.get("/api/v1/conversations/tidak-ada", headers=auth(TOKEN_A))
    assert r.status_code == 404
