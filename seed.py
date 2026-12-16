import argparse
import os
import random
import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .db import SCHEMA, connection, data_directory
from .security import hash_password


def validate_database(path):
    expected = {
        "users": ("id", "login", "display_name", "role", "password_salt", "password_hash"),
        "tickets": ("id", "owner_id", "title", "description", "status", "created_at", "updated_at"),
        "comments": ("id", "ticket_id", "author_id", "body", "created_at"),
        "sessions": ("sid_hash", "user_id", "csrf_token", "expires_at"),
    }
    try:
        with closing(sqlite3.connect(path)) as db:
            for table, columns in expected.items():
                if tuple(row[1] for row in db.execute(f"PRAGMA table_info({table})")) != columns:
                    raise RuntimeError("Database schema is incomplete or unsupported")
            if db.execute("PRAGMA quick_check").fetchone()[0] != "ok" or db.execute("PRAGMA foreign_key_check").fetchone():
                raise RuntimeError("Database integrity check failed")
            if not db.execute("SELECT 1 FROM users LIMIT 1").fetchone():
                raise RuntimeError("Database has no user accounts")
    except sqlite3.Error as error:
        raise RuntimeError("Database could not be validated") from error


def populate(directory, seed):
    rng = random.Random(seed)
    with connection(directory) as db:
        db.executescript(SCHEMA)
        for login, name, role, password in (
            ("alice", "Алиса", "requester", "alice_pass"),
            ("hans", "Hans", "requester", "hans_pass"),
            ("support", "Служба поддержки", "support", "support_pass"),
        ):
            salt, digest = hash_password(password)
            db.execute("INSERT INTO users(login,display_name,role,password_salt,password_hash) VALUES (?,?,?,?,?)",
                       (login, name, role, salt, digest))
        examples = [
            (1, "Не работает принтер", "Принтер в учебной аудитории не печатает.", "open"),
            (2, "Не удаётся войти в личный кабинет", "После смены пароля не получается войти.", "in_progress"),
            (1, "Ноутбук не подключается к Wi-Fi", "Не удаётся подключиться к сети в библиотеке.", "closed"),
            (2, "Ошибка в фамилии на пропуске", "В фамилии на новом пропуске пропущена буква.", "open"),
            (1, "Сканер сохраняет одну страницу", "Нужно собрать несколько страниц в один PDF.", "in_progress"),
            (2, "Нет звука в аудитории", "Колонки не работают при подключении ноутбука.", "closed"),
        ]
        base = datetime(2026, 10, 1, 9, 0, tzinfo=timezone.utc)
        for index, (owner, title, description, status) in enumerate(examples):
            stamp = (base + timedelta(minutes=index * 10 + rng.randrange(5))).isoformat().replace("+00:00", "Z")
            db.execute("INSERT INTO tickets(owner_id,title,description,status,created_at,updated_at) VALUES (?,?,?,?,?,?)",
                       (owner, title, description, status, stamp, stamp))
        for index, (ticket_id, author_id, body) in enumerate((
            (1, 1, "Перезапуск не помог.\nБумага в лотке есть."),
            (1, 3, "Укажите номер аудитории."),
            (2, 3, "Какое сообщение появляется при входе?"),
            (2, 2, "«Учётная запись временно заблокирована». Через час ошибка повторилась."),
            (5, 3, "Выберите в настройках многостраничный PDF."),
            (6, 3, "Заменили аудиокабель. Звук работает."),
        )):
            stamp = (base + timedelta(hours=2, minutes=index * 7)).isoformat().replace("+00:00", "Z")
            db.execute("INSERT INTO comments(ticket_id,author_id,body,created_at) VALUES (?,?,?,?)",
                       (ticket_id, author_id, body, stamp))
            db.execute("UPDATE tickets SET updated_at = ? WHERE id = ?", (stamp, ticket_id))


def initialize(data_dir=None, seed=2026, reset=False):
    directory = Path(data_dir) if data_dir is not None else data_directory()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "helpdesk.sqlite3"
    if path.exists() and not reset:
        validate_database(path)
        return path
    with tempfile.TemporaryDirectory(prefix=".seed-", dir=directory) as temporary:
        prepared = Path(temporary) / path.name
        populate(temporary, seed)
        validate_database(prepared)
        os.replace(prepared, path)
    return path


def main():
    parser = argparse.ArgumentParser(description="Restore the Helpdesk sample database.")
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--data-dir", type=Path)
    args = parser.parse_args()
    path = initialize(args.data_dir, args.seed, reset=True)
    print(f"Database ready: {path}")


if __name__ == "__main__":
    main()
