import json
import os
import secrets
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

from werkzeug.security import generate_password_hash

ROOT = Path(__file__).parent
DATA = Path(os.environ.get("ATLAS_DATA", "state"))
DEFAULT = dict(
    provider="off",
    local_url="http://127.0.0.1:8080/v1",
    local_model="local",
    proxy_url="http://127.0.0.1:4000/v1",
    proxy_model="news",
    openai_model="gpt-6-luna",
    interval=300,
    adaptive=True,
    hourly=12,
    duty=65,
    timeout=180,
    threshold=80,
    images=True,
    paused=False,
    days=30,
    stream="",
    broadcast=False,
    bulletin_count=5,
    bulletin_minutes=20,
    keywords="alerte,breaking news,urgent,flash info",
    hours="06,12,19,23",
    zone="Europe/Paris",
)


@contextmanager
def db():
    c = sqlite3.connect(DATA / "journal.db", timeout=10)
    c.row_factory = sqlite3.Row
    try:
        with c:
            yield c
    finally:
        c.close()


def rows(sql, *args):
    with db() as c:
        return [dict(r) for r in c.execute(sql, args)]


def one(sql, *args):
    return next(iter(rows(sql, *args)), {})


def run(sql, *args):
    with db() as c:
        return c.execute(sql, args).rowcount


def get(k, fallback=None):
    r = one("select value from kv where k=?", k)
    return json.loads(r["value"]) if r else fallback


def put(k, v):
    run("insert or replace into kv values(?,?)", k, json.dumps(v))


def cfg():
    return DEFAULT | get("settings", {})


def now():
    return int(time.time())


def log(area, msg):
    run("insert into logs values(?,?,?)", now(), area, msg[:250])


def init():
    os.umask(0o077)
    DATA.mkdir(parents=True, exist_ok=True)
    with db() as c:
        c.executescript("""
  pragma journal_mode=WAL;
  create table if not exists kv(k text primary key,value text);
  create table if not exists feeds(id integer primary key autoincrement,url text unique,name text,category text,active int,due int,last int default 0,etag text,modified text,fail int default 0,error text default '',total int default 0);
  create table if not exists stories(id integer primary key autoincrement,url text unique,source text,category text,title text,body text,published int,arrival int,candidate text,score int,summary text default '',headline text default '',model text default '',tries int default 0,retry int default 0,saved int default 0,hidden int default 0,photo text default '',media_attempt int default 0);
  create index if not exists recent on stories(published desc);
  create table if not exists logs(at int,area text,msg text);
  create table if not exists editions(id text primary key,at int,name text,items text);
  create table if not exists calls(at int,model text,seconds real,ok int);
  """)
        if not c.execute("select 1 from kv where k='host'").fetchone():
            password = os.getenv("ATLAS_PASSWORD") or secrets.token_urlsafe(16)
            if len(password) < 12:
                raise SystemExit("ATLAS_PASSWORD doit comporter 12 caractères minimum")
            if not os.getenv("ATLAS_PASSWORD"):
                print(
                    "Mot de passe initial Nova Atlas (à conserver) •",
                    password,
                    flush=True,
                )
            for k, v in dict(
                host=uuid.uuid4().urn,
                secret=secrets.token_hex(32),
                password=generate_password_hash(password),
            ).items():
                c.execute("insert into kv values(?,?)", (k, json.dumps(v)))
            offset = 0
            for url, cat in json.loads((ROOT / "feeds.json").read_text()).items():
                name = urlsplit(url).hostname.removeprefix("www.")
                active = any(
                    x in url
                    for x in (
                        "france24.com/fr/rss",
                        "francetvinfo.fr",
                        "feeds.bbci.co.uk/news/world",
                        "01net.com",
                        "sciencesetavenir.fr",
                        "lefigaro.fr/rss/figaro_economie",
                        "allocine.fr",
                        "sport.fr/feed",
                        "next.ink/feed",
                        "liberation.fr/arc",
                    )
                )
                c.execute(
                    "insert into feeds(url,name,category,active,due) values(?,?,?,?,?)",
                    (url, name, cat, int(active), now() + offset),
                )
                if active:
                    offset += 13
    run("update stories set media_attempt=0 where media_attempt=-1")
