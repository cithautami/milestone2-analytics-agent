"""Verifikasi bearer token demo -> identitas server-side.

- Token dibandingkan dengan hmac.compare_digest (tahan timing attack).
- user_id HANYA berasal dari token yang cocok; user_id dari body/query klien
  tidak pernah dipakai untuk otorisasi.
- Bila token demo belum dikonfigurasi, semua request ditolak 401 (fail closed).
"""

import logging
import os
from hmac import compare_digest
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

logger = logging.getLogger(__name__)

security = HTTPBearer(auto_error=False)


def _daftar_token() -> tuple[tuple[str, str], ...]:
    token_a = os.getenv("DEMO_TOKEN_A", "").strip()
    token_b = os.getenv("DEMO_TOKEN_B", "").strip()
    if not token_a or not token_b or token_a == token_b:
        logger.error("DEMO_TOKEN_A dan DEMO_TOKEN_B harus terisi dan berbeda.")
        return ()
    return ((token_a, "user_a"), (token_b, "user_b"))


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
) -> str:
    error = HTTPException(
        status_code=401,
        detail="Token tidak valid.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise error

    token_masuk = credentials.credentials.encode("utf-8")
    cocok = None
    for token_tersimpan, user_id in _daftar_token():
        # Bandingkan semua token agar waktu respons tidak membocorkan urutan
        if compare_digest(token_masuk, token_tersimpan.encode("utf-8")):
            cocok = user_id
    if cocok is None:
        raise error
    return cocok
