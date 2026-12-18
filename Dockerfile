# Image tunggal untuk service `api` (uvicorn) dan `ui` (streamlit).
# Secret TIDAK dimasukkan ke image: semua diberikan saat runtime lewat env_file .env.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    SQLITE_PATH=/app/data/conversations.sqlite3

WORKDIR /app

# Dependency dulu agar layer cache efisien
COPY requirements.txt .
RUN pip install -r requirements.txt

# Kode aplikasi (.dockerignore mencegah .env, .venv, cache, dan SQLite ikut)
COPY app.py ./
COPY .streamlit ./.streamlit
COPY src ./src
COPY tests ./tests

# User non-root + direktori data yang dapat ditulis (dipasang named volume)
RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/data \
    && chown -R appuser:appuser /app/data
USER appuser

EXPOSE 8000 8501

# Default: API. Service `ui` menimpa command di compose.yaml.
CMD ["uvicorn", "src.api:app", "--host", "0.0.0.0", "--port", "8000"]
