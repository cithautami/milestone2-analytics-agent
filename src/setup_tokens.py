from pathlib import Path
from secrets import token_urlsafe

from dotenv import dotenv_values, set_key

# Lokasi .env di folder utama Analytics-Agent
env_path = Path(__file__).resolve().parents[1] / ".env"
env_path.touch(exist_ok=True)

konfigurasi = dotenv_values(env_path)

for nama in ("DEMO_TOKEN_A", "DEMO_TOKEN_B"):
    nilai_lama = (konfigurasi.get(nama) or "").strip()

    if not nilai_lama:
        set_key(str(env_path), nama, token_urlsafe(32))

print("Token demo A dan B sudah tersedia di .env.")