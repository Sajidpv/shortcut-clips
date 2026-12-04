import json
import sqlite3
import threading
import time
import uuid
from . import paths

_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects(
 id TEXT PRIMARY KEY, youtube_url TEXT, title TEXT DEFAULT '', thumbnail_url TEXT DEFAULT '',
 duration_s REAL DEFAULT 0, status TEXT, step TEXT DEFAULT '', progress REAL DEFAULT 0,
 error TEXT DEFAULT '', options TEXT DEFAULT '{}', cancel INTEGER DEFAULT 0, created_at REAL);
CREATE TABLE IF NOT EXISTS clips(
 id TEXT PRIMARY KEY, project_id TEXT, start_s REAL, end_s REAL, title TEXT, hook TEXT,
 score REAL, reason TEXT, hashtags TEXT, description TEXT, thumbnail_url TEXT DEFAULT '',
 edit_spec TEXT DEFAULT '{}', created_at REAL);
CREATE TABLE IF NOT EXISTS renders(
 id TEXT PRIMARY KEY, clip_id TEXT, status TEXT, progress REAL DEFAULT 0, output_url TEXT DEFAULT '',
 srt_url TEXT DEFAULT '', error TEXT DEFAULT '', spec TEXT DEFAULT '{}', created_at REAL);
CREATE TABLE IF NOT EXISTS brand_kits(
 id TEXT PRIMARY KEY, name TEXT, handle TEXT DEFAULT '', platform TEXT DEFAULT 'youtube',
 logo_asset_id TEXT, fonts TEXT DEFAULT '[]', colors TEXT DEFAULT '{}', defaults TEXT DEFAULT '{}',
 is_default INTEGER DEFAULT 0, created_at REAL);
CREATE TABLE IF NOT EXISTS assets(
 id TEXT PRIMARY KEY, kind TEXT, name TEXT, path TEXT, duration_s REAL DEFAULT 0,
 license_note TEXT DEFAULT '', created_at REAL);
CREATE TABLE IF NOT EXISTS seo_cache(k TEXT PRIMARY KEY, v TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT);
"""


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def conn():
    c = sqlite3.connect(paths.DATA / "app.db", timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    return c


def init():
    paths.ensure_dirs()
    with _lock, conn() as c:
        c.executescript(SCHEMA)
        pc = [r["name"] for r in c.execute("PRAGMA table_info(projects)")]
        for col, typ in (("tasks", "TEXT DEFAULT '[]'"), ("started_at", "REAL"), ("finished_at", "REAL"),
                         ("mashup_url", "TEXT DEFAULT ''"), ("mashup_segments", "INTEGER DEFAULT 0"),
                         ("split_parts", "TEXT DEFAULT '[]'")):
            if col not in pc:
                c.execute(f"ALTER TABLE projects ADD COLUMN {col} {typ}")
        for col, typ in (("ai_provider", "TEXT DEFAULT ''"), ("ai_model", "TEXT DEFAULT ''")):
            if col not in pc:
                c.execute(f"ALTER TABLE projects ADD COLUMN {col} {typ}")
        rc = [r["name"] for r in c.execute("PRAGMA table_info(renders)")]
        if "snapshot" not in rc:
            c.execute("ALTER TABLE renders ADD COLUMN snapshot TEXT DEFAULT '{}'")
        if "meta" not in pc:
            c.execute("ALTER TABLE projects ADD COLUMN meta TEXT DEFAULT '{}'")
        if "error_code" not in pc:
            c.execute("ALTER TABLE projects ADD COLUMN error_code TEXT DEFAULT ''")
        cols = [r["name"] for r in c.execute("PRAGMA table_info(clips)")]
        if "original" not in cols:
            c.execute("ALTER TABLE clips ADD COLUMN original TEXT DEFAULT '{}'")
        if "seo" not in cols:
            c.execute("ALTER TABLE clips ADD COLUMN seo TEXT DEFAULT '{}'")


def q(sql, args=()):
    with _lock:
        c = conn()
        try:
            rows = [dict(r) for r in c.execute(sql, args).fetchall()]
            return rows
        finally:
            c.close()


def one(sql, args=()):
    r = q(sql, args)
    return r[0] if r else None


def ex(sql, args=()):
    with _lock:
        c = conn()
        try:
            c.execute(sql, args)
            c.commit()
        finally:
            c.close()


def update(table, id_, **fields):
    if not fields:
        return
    cols = ", ".join(f"{k}=?" for k in fields)
    vals = [json.dumps(v) if isinstance(v, (dict, list)) else v for v in fields.values()]
    ex(f"UPDATE {table} SET {cols} WHERE id=?", (*vals, id_))


def insert(table, **fields):
    cols = ", ".join(fields)
    ph = ", ".join("?" for _ in fields)
    vals = [json.dumps(v) if isinstance(v, (dict, list)) else v for v in fields.values()]
    ex(f"INSERT INTO {table}({cols}) VALUES({ph})", vals)


def now():
    return time.time()
