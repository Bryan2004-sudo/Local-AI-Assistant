"""Passphrase-encrypted, atomic SQLite snapshots. No plaintext journal on disk."""

import base64
import json
import os
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

MAX_VAULT = 48 * 1024 * 1024


def unseal(cipher, token):
    try:
        canonical = base64.urlsafe_b64encode(
            base64.b64decode(token, altchars=b"-_", validate=True)
        )
    except ValueError:
        raise InvalidToken from None
    if canonical != token:
        raise InvalidToken
    return cipher.decrypt(token)


class Vault:
    """SQLite is RAM-only. Each committed mutation replaces an encrypted snapshot."""

    def __init__(self, path, password):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        exists = self.path.exists()
        if exists and self.path.stat().st_size > MAX_VAULT:
            raise ValueError("Vault too large")
        blob = self.path.read_bytes() if exists else b""
        if exists and (len(blob) < 22 or blob[:5] != b"NOVA1"):
            raise ValueError("Invalid vault")
        self.salt = blob[5:21] if exists else os.urandom(16)
        key = Scrypt(salt=self.salt, length=32, n=2**16, r=8, p=1).derive(
            password.encode()
        )
        self.cipher = Fernet(base64.urlsafe_b64encode(key))
        self.db = sqlite3.connect(":memory:")
        if exists:
            self.db.deserialize(unseal(self.cipher, blob[21:]))
        self.db.execute(
            "create table if not exists records(id integer primary key, kind text, title text, body text)"
        )
        self.db.execute("pragma temp_store=memory")
        self.db.execute("pragma trusted_schema=off")
        if not exists:
            self.save()

    def save(self):
        blob = b"NOVA1" + self.salt + self.cipher.encrypt(self.db.serialize())
        if len(blob) > MAX_VAULT:
            raise ValueError("Vault is full. Export or remove older records.")
        fd, tmp = tempfile.mkstemp(dir=self.path.parent)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(blob)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
        finally:
            Path(tmp).unlink(missing_ok=True)

    def write(self, sql, args):
        previous = self.db.serialize()
        try:
            cur = self.db.execute(sql, args)
            self.db.commit()
            self.save()
            return cur.lastrowid
        except Exception:
            self.db.rollback()
            self.db.deserialize(previous)
            raise

    def add(self, kind, title, body):
        return self.write(
            "insert into records(kind,title,body) values(?,?,?)", (kind, title, body)
        )

    def update(self, ident, body):
        self.write("update records set body=? where id=?", (body, ident))

    def rows(self, kind):
        return self.db.execute(
            "select id,title,body from records where kind=? order by id desc", (kind,)
        ).fetchall()

    def change(self, callback, action):
        """Commit the change and a content-free activity entry together."""
        previous = self.db.serialize()
        try:
            with self.db:
                value = callback(self.db)
                now = datetime.now(timezone.utc).isoformat(timespec="seconds")
                self.db.execute(
                    "INSERT INTO records(kind,title,body) VALUES ('Activity',?,?)",
                    (now, action),
                )
                self.db.execute(
                    "DELETE FROM records WHERE kind='Activity' AND id NOT IN (SELECT id FROM records WHERE kind='Activity' ORDER BY id DESC LIMIT 500)"
                )
            self.save()
            return value
        except Exception:
            self.db.rollback()
            self.db.deserialize(previous)
            raise

    def settings(self):
        rows = self.rows("Settings")
        return json.loads(rows[0][2]) if rows else {}

    def apply_settings(self, values):
        def commit(db):
            db.execute("delete from records where kind='Settings'")
            db.execute(
                "insert into records(kind,title,body) values('Settings','Preferences',?)",
                (json.dumps(values),),
            )

        self.change(commit, "Preferences saved")

    def encrypted_backup(self):
        return self.path.read_bytes()

    def restore(self, blob, password):
        if len(blob) > MAX_VAULT or not blob.startswith(b"NOVA1"):
            raise ValueError("Invalid backup")
        salt = blob[5:21]
        key = Scrypt(salt=salt, length=32, n=2**16, r=8, p=1).derive(password.encode())
        raw = unseal(Fernet(base64.urlsafe_b64encode(key)), blob[21:])
        candidate = sqlite3.connect(":memory:")
        try:
            candidate.deserialize(raw)
            candidate.execute("pragma trusted_schema=off")
            schema = candidate.execute(
                "select type,name from sqlite_master where name not like 'sqlite_%'"
            ).fetchall()
            fields = candidate.execute("pragma table_info(records)").fetchall()
            if (
                schema != [("table", "records")]
                or [f[1] for f in fields] != ["id", "kind", "title", "body"]
                or candidate.execute("pragma integrity_check").fetchone() != ("ok",)
            ):
                raise ValueError("Unrecognized backup")
            for kind, title, body in candidate.execute(
                "select kind,title,body from records"
            ):
                if not all(isinstance(x, str) for x in (kind, title, body)):
                    raise ValueError("Invalid backup records")
                if kind == "Chat":
                    msgs = json.loads(body)
                    if not isinstance(msgs, list) or any(
                        not isinstance(m, dict)
                        or m.get("role") not in ("assistant", "user")
                        or not isinstance(m.get("content"), str)
                        for m in msgs
                    ):
                        raise ValueError("Invalid chat")
                if kind == "Settings" and not isinstance(json.loads(body), dict):
                    raise ValueError("Invalid settings")
            previous = self.db.serialize()
            try:
                self.db.deserialize(raw)
                self.change(
                    lambda db: db.execute("delete from records where kind='Settings'"),
                    "Backup restored",
                )
            except Exception:
                self.db.deserialize(previous)
                raise
        finally:
            candidate.close()
