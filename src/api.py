"""Backend API Agent Analitik Pengiriman.

Kontrak endpoint mengikuti brief.md bagian 5. Semua endpoint selain /healthz
wajib Bearer token; identitas diambil dari token (src/auth.py), lalu setiap
operasi percakapan (list/read/send) difilter dengan user_id tersebut.
Percakapan milik orang lain -> 404 agar keberadaannya tidak terungkap.
"""

import logging
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from src.agent_service import AgentServiceError, answer_question
from src.auth import get_current_user
from src.database import get_connection, init_db

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# menyiapkan tabel ketika API menyala
@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Analytics Agent API",
    lifespan=lifespan,
)


# Error validasi input -> JSON aman {"detail": "..."} tanpa echo input
@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={"detail": "Input tidak valid. Kirim JSON {\"content\": \"...\"} maksimal 2000 karakter."},
    )


# Error tak terduga -> 500 tanpa stack trace
@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception):
    logger.error("Error tak terduga: %s", type(exc).__name__)
    return JSONResponse(status_code=500, content={"detail": "Terjadi kesalahan internal."})


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/api/v1/me")
def read_current_user(
    user_id: str = Depends(get_current_user),
):
    return {"user_id": user_id}


#membuat percakapan milik pengguna yang terautentikasi
@app.post("/api/v1/conversations", status_code=201)
def create_conversation(
    user_id: str = Depends(get_current_user),
):
    conversation_id = str(uuid4())
    waktu = datetime.now(timezone.utc).isoformat()
    judul = "Percakapan baru"

    try:
        with get_connection() as conn:
            conn.execute(
                """
                INSERT INTO conversations
                    (id, user_id, title, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (conversation_id, user_id, judul, waktu, waktu),
            )
    except (sqlite3.Error, OSError):
        raise HTTPException(
            status_code=503,
            detail="Penyimpanan percakapan sedang tidak tersedia.",
        ) from None

    return {
        "id": conversation_id,
        "title": judul,
        "updated_at": waktu,
    }

#daftar percakapan milik pengguna yang sedang masuk
@app.get("/api/v1/conversations")
def list_conversations(
    user_id: str = Depends(get_current_user),
):
    try:
        with get_connection() as conn:
            rows = conn.execute(
                """
                SELECT id, title, updated_at
                FROM conversations
                WHERE user_id = ?
                ORDER BY updated_at DESC, id DESC
                LIMIT 100
                """,
                (user_id,),
            ).fetchall()
    except (sqlite3.Error, OSError):
        raise HTTPException(
            status_code=503,
            detail="Penyimpanan percakapan sedang tidak tersedia.",
        ) from None

    return {
        "conversations": [dict(row) for row in rows]
    }

#  membaca percakapan milik pengguna
@app.get("/api/v1/conversations/{conversation_id}")
def read_conversation(
    conversation_id: str,
    user_id: str = Depends(get_current_user),
):
    try:
        with get_connection() as conn:
            conversation = conn.execute(
                """
                SELECT id
                FROM conversations
                WHERE id = ? AND user_id = ?
                """,
                (conversation_id, user_id),
            ).fetchone()

            if conversation is None:
                raise HTTPException(
                    status_code=404,
                    detail="Percakapan tidak ditemukan.",
                )

            # Ambil maksimal 200 pesan terbaru
            rows = conn.execute(
                """
                SELECT role, content, created_at
                FROM messages
                WHERE conversation_id = ?
                ORDER BY id DESC
                LIMIT 200
                """,
                (conversation_id,),
            ).fetchall()

    except (sqlite3.Error, OSError):
        raise HTTPException(
            status_code=503,
            detail="Penyimpanan percakapan sedang tidak tersedia.",
        ) from None

    return {
        "id": conversation["id"],
        "messages": [dict(row) for row in reversed(rows)],
    }

# Tambahan endpoint untuk mengirim pesan ke agent dan menyimpan percakapan milik pengguna
# Bentuk pesan yang diterima API (field lain seperti user_id diabaikan)
class MessageInput(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


# Mengirim pesan dalam percakapan milik pengguna
@app.post("/api/v1/conversations/{conversation_id}/messages")
async def send_message(
    conversation_id: str,
    payload: MessageInput,
    user_id: str = Depends(get_current_user),
):
    content = payload.content.strip()

    if not content:
        raise HTTPException(
            status_code=400,
            detail="Pesan tidak boleh kosong.",
        )

    waktu_user = datetime.now(timezone.utc).isoformat()

    # Periksa pemilik sebelum memanggil agent
    try:
        with get_connection() as conn:
            conversation = conn.execute(
                "SELECT id FROM conversations WHERE id = ? AND user_id = ?",
                (conversation_id, user_id),
            ).fetchone()

            if conversation is None:
                raise HTTPException(
                    status_code=404,
                    detail="Percakapan tidak ditemukan.",
                )

            rows = conn.execute(
                """
                SELECT role, content
                FROM messages
                WHERE conversation_id = ?
                ORDER BY id DESC
                LIMIT 20
                """,
                (conversation_id,),
            ).fetchall()

        riwayat = [dict(row) for row in reversed(rows)]

    except (sqlite3.Error, OSError):
        raise HTTPException(
            status_code=503,
            detail="Penyimpanan percakapan sedang tidak tersedia.",
        ) from None

    riwayat.append({"role": "user", "content": content})

    # Jalankan agent
    try:
        hasil = await answer_question(riwayat)
    except AgentServiceError:
        raise HTTPException(
            status_code=503,
            detail="Agent atau database Gold belum dapat memproses pesan. Coba kembali nanti.",
        ) from None

    waktu_jawaban = datetime.now(timezone.utc).isoformat()
    judul = content.replace("\n", " ")[:60]

    # Simpan pesan pengguna dan jawaban dalam satu transaksi
    try:
        with get_connection() as conn:
            updated = conn.execute(
                """
                UPDATE conversations
                SET updated_at = ?,
                    title = CASE
                        WHEN title = 'Percakapan baru' THEN ?
                        ELSE title
                    END
                WHERE id = ? AND user_id = ?
                """,
                (waktu_jawaban, judul, conversation_id, user_id),
            )

            if updated.rowcount != 1:
                raise HTTPException(
                    status_code=404,
                    detail="Percakapan tidak ditemukan.",
                )

            conn.executemany(
                """
                INSERT INTO messages
                    (conversation_id, role, content, created_at)
                VALUES (?, ?, ?, ?)
                """,
                [
                    (conversation_id, "user", content, waktu_user),
                    (
                        conversation_id,
                        "assistant",
                        hasil["answer"],
                        waktu_jawaban,
                    ),
                ],
            )

    except (sqlite3.Error, OSError):
        raise HTTPException(
            status_code=503,
            detail="Penyimpanan percakapan sedang tidak tersedia.",
        ) from None

    return {
        "conversation_id": conversation_id,
        "answer": hasil["answer"],
        "data_basis": hasil["data_basis"],
        "outcome": hasil["outcome"],
    }
