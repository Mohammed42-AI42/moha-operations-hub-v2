# Copyright (c) 2026 Mohammed Ayed Alharthi (محمد عايض الحارثي).
# All rights reserved for the author's original contributions to MOHA.
# Third-party libraries and components remain subject to their respective licenses.
# Authorship/ownership claims must match the actual human contributions and agreements.

"""Portable, checksummed backup/restore for SQLite and PostgreSQL."""
import base64, hashlib, json, os
from datetime import date, datetime
import click
from sqlalchemy import Date, DateTime, text

SKIP = {"rate_hit"}

def _digest(tables): return hashlib.sha256(json.dumps(tables, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
def _tables(db): return [t for t in db.metadata.sorted_tables if t.name not in SKIP]
def _encode(value):
    if isinstance(value, (bytes, bytearray, memoryview)):
        return {"__moha_binary__": base64.b64encode(bytes(value)).decode("ascii")}
    return value
def _decode(value):
    if isinstance(value, dict) and set(value) == {"__moha_binary__"}:
        try: return base64.b64decode(value["__moha_binary__"], validate=True)
        except Exception as exc: raise ValueError("backup contains invalid binary data") from exc
    return value

def dump(db, path):
    options = {"isolation_level": "REPEATABLE READ"} if db.engine.dialect.name == "postgresql" else {}
    with db.engine.connect().execution_options(**options) as c:
        tables = {t.name: [{k: v.isoformat() if isinstance(v, date) else _encode(v) for k, v in r._mapping.items()}
                           for r in c.execute(t.select())] for t in _tables(db)}
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)  # holds password hashes; never overwrite
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"format": 1, "sha256": _digest(tables), "tables": tables}, f, ensure_ascii=False)

def load(db, path):
    with open(path, encoding="utf-8") as f: data = json.load(f)
    if data.get("format") != 1 or data.get("sha256") != _digest(data.get("tables")):
        raise ValueError("backup is damaged or not a MOHA backup")
    known = {t.name: t for t in _tables(db)}
    for name, rows in data["tables"].items():
        if name not in known or any(set(r) - set(known[name].columns.keys()) for r in rows):
            raise ValueError("backup does not match this version: " + name)
    return data["tables"]

def restore(db, path):
    tables = load(db, path)
    safety = f"{path}.before-restore-{datetime.now():%Y%m%d%H%M%S%f}.json"
    dump(db, safety)
    with db.engine.begin() as c:  # one transaction: any failure leaves the data as it was
        for t in reversed(_tables(db)): c.execute(t.delete())
        for t in _tables(db):
            rows = tables.get(t.name, [])
            for r in rows:
                for col in t.columns:
                    if r.get(col.name) and isinstance(col.type, (Date, DateTime)):
                        kind = datetime if isinstance(col.type, DateTime) else date
                        r[col.name] = kind.fromisoformat(r[col.name])
                    elif r.get(col.name) is not None:
                        r[col.name] = _decode(r[col.name])
            if rows: c.execute(t.insert(), rows)
            if db.engine.dialect.name == "postgresql" and "id" in t.columns and t.c.id.type.python_type is int:
                c.execute(text(f"SELECT setval(pg_get_serial_sequence('\"{t.name}\"','id'), COALESCE(MAX(id),0)+1, false) FROM \"{t.name}\""))
    return safety

def register(app, db):
    @app.cli.command("backup")
    @click.argument("path")
    def backup_cmd(path):
        dump(db, path); load(db, path); click.echo("Backup written and verified: " + path)

    @app.cli.command("restore")
    @click.argument("path")
    @click.option("--yes", is_flag=True, help="Confirm replacing ALL current data.")
    def restore_cmd(path, yes):
        rows = sum(map(len, load(db, path).values()))
        if not yes: raise click.ClickException(f"Valid backup ({rows} rows). Re-run with --yes to replace ALL data.")
        click.echo("Restored. Previous data saved to " + restore(db, path))
