"""Один раз создаёт локальные пароли перед первым запуском Compose."""
from pathlib import Path
from secrets import token_urlsafe

path = Path(__file__).with_name(".env")
text = path.read_text(encoding="utf-8") if path.exists() else ""
existing = {line.partition("=")[0].strip() for line in text.splitlines()}
with path.open("a", encoding="utf-8") as file:
    if text and not text.endswith("\n"):
        file.write("\n")
    for name in ("DB_ADMIN_PASSWORD", "APP_DB_PASSWORD", "SECRET_KEY",
                 "ADMIN_PASSWORD", "SELLER_PASSWORD"):
        if name not in existing:
            length = 12 if name in ("ADMIN_PASSWORD", "SELLER_PASSWORD") else 24
            file.write(f"{name}={token_urlsafe(length)}\n")
            print("Добавлена настройка", name)
