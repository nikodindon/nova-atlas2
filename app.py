import json
import os
import secrets
import time
from collections import deque
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from flask import (
    Flask,
    abort,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
)
from waitress import serve
from werkzeug.security import check_password_hash, generate_password_hash

import collect
import models
import store as s
import workers
import radio

app = Flask(__name__)
app.config.update(
    MAX_CONTENT_LENGTH=65536,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    PERMANENT_SESSION_LIFETIME=86400 * 14,
    SESSION_COOKIE_SECURE=os.getenv("ATLAS_HTTPS") == "1",
)
attempts = deque(maxlen=10)


def boot():
    s.init()
    app.secret_key = s.get("secret")


@app.before_request
def guard():
    if request.endpoint == "static":
        return
    if request.method == "POST":
        csrf = request.headers.get("X-CSRF-Token") or request.form.get("csrf")
        if not csrf or csrf != session.get("csrf"):
            abort(403)
    if request.endpoint != "login" and session.get("user") != s.get("version", 1):
        if request.path.startswith("/api"):
            abort(401)
        return redirect("/login")


@app.after_request
def secure(r):
    r.headers.update(
        {
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Cache-Control": "private, no-store",
            "Content-Security-Policy": "default-src 'self'; img-src 'self'; media-src 'self' https: http:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
        }
    )
    return r


@app.route("/login", methods=["GET", "POST"])
def login():
    session.setdefault("csrf", secrets.token_urlsafe(32))
    if request.method == "POST":
        if len(attempts) >= 10 and attempts[0] > time.time() - 60:
            abort(429)
        attempts.append(time.time())
        if check_password_hash(s.get("password"), request.form.get("password", "")):
            session.clear()
            session.permanent = True
            session.update(user=s.get("version", 1), csrf=secrets.token_urlsafe(32))
            return redirect("/")
    return render_template("login.html", error=request.method == "POST")


@app.get("/")
def home():
    return render_template("index.html")


@app.get("/image/<int:i>")
def image(i):
    return send_from_directory(s.DATA.resolve(), f"{i}.webp")


@app.get("/auth/callback")
def callback():
    try:
        models.finish(request.args)
    except Exception:
        s.log("OAuth", "Connexion refusée ou expirée. Relancer depuis les réglages.")
        return redirect("/#admin-error")
    return redirect("/#admin-ok")


@app.get("/api/news")
def news():
    q = request.args.get("q", "")[:100]
    page = max(0, request.args.get("page", 0, type=int))
    where = "hidden=0"
    args = []
    if q:
        where += " and (title||' '||headline||' '||source||' '||summary) like ?"
        args.append("%" + q + "%")
    cats = request.args.getlist("cat")[:40]
    if cats:
        where += " and category in (" + ",".join("?" * len(cats)) + ")"
        args += cats
    mode = request.args.get("mode")
    if mode == "saved":
        where += " and saved=1"
    sort = "published desc,id desc"
    if mode == "home":
        sort = f"(published>{s.now()-43200}) desc,score desc,published desc,id desc"
    records = s.rows(
        f"select * from stories where {where} order by {sort} limit 41 offset ?",
        *args,
        page * 40,
    )
    c = s.cfg()
    return dict(
        items=records[:40],
        latest=(
            s.rows(
                f"select * from stories where {where} order by published desc,id desc limit 6",
                *args,
            )
            if mode == "home" and not page and not q
            else []
        ),
        more=len(records) > 40,
        categories=[
            r["category"]
            for r in s.rows(
                "select distinct category from feeds where active=1 union select category from stories where hidden=0 order by category"
            )
        ],
        threshold=c["threshold"],
        stream=c["stream"],
        last=s.one("select max(last) t from feeds")["t"],
        active=s.one("select count(*) n from feeds where active=1")["n"],
        paused=c["paused"],
    )


@app.get("/api/editions")
def editions():
    data = s.rows("select * from editions order by at desc limit 100")
    for d in data:
        d["items"] = json.loads(d["items"])
    return data


@app.get("/api/admin")
def admin():
    return dict(
        radio=radio.status,
        settings=s.cfg(),
        cadence=collect.cadence(s.cfg()),
        feeds=s.rows("select * from feeds order by active desc,name"),
        logs=s.rows("select * from logs order by rowid desc limit 60"),
        oauth=bool(s.get("oauth")),
        keys={p: bool(s.get(p + "_key", {}).get("key")) for p in ["proxy", "local"]},
        calls=s.one(
            "select count(*) n,round(avg(seconds),1) latency, sum(ok) ok from calls where at>?",
            s.now() - 3600,
        ),
        queue=s.one(
            "select count(*) n,sum(tries>=3) failed from stories where hidden=0 and summary='' and published>?",
            s.now() - 86400,
        ),
        total=s.one("select count(*) n,sum(photo!='') pics from stories"),
        next=s.get("next", 0),
        stories=s.rows(
            "select id,title,hidden,summary,score,tries from stories order by arrival desc,id desc limit 100"
        ),
    )


def require(ok):
    if not ok:
        abort(400)


def endpoint(url):
    p = urlsplit(url)
    return (
        p.scheme in ("http", "https")
        and p.hostname
        and not p.username
        and not p.query
        and not p.fragment
    )


def configure(d):
    c = {k: d[k] for k in s.DEFAULT}
    require(c["provider"] in ("off", "local", "proxy", "openai"))
    for key, a, b in [
        ("interval", 60, 3600),
        ("hourly", 1, 600),
        ("timeout", 10, 900),
        ("duty", 5, 100),
        ("threshold", 50, 100),
        ("days", 1, 365),
        ("bulletin_count", 1, 10),
        ("bulletin_minutes", 5, 180),
    ]:
        c[key] = int(c[key])
        require(a <= c[key] <= b)
    for k in ["images", "paused", "adaptive", "broadcast"]:
        require(type(c[k]) == bool)
    require(all(0 <= int(x) <= 23 for x in c["hours"].split(",")))
    ZoneInfo(c["zone"])
    require(not c["stream"] or endpoint(c["stream"]))
    for p in ("local", "proxy", "openai"):
        require(0 < len(c[p + "_model"].strip()) <= 200)
        if p == "openai":
            continue
        url = c[p + "_url"]
        require(endpoint(url))
    old = s.cfg()
    for p in ("local", "proxy"):
        if (
            d.get(p + "_key")
            or d.get(p + "_forget")
            or old[p + "_url"] != c[p + "_url"]
        ):
            s.put(
                p + "_key",
                {
                    "url": c[p + "_url"],
                    "key": (
                        "" if d.get(p + "_forget") else d.get(p + "_key", "").strip()
                    ),
                },
            )
    if c["interval"] != old["interval"]:
        s.run("update feeds set due=last+? where fail=0 and last>0", c["interval"])
    if c["provider"] != old["provider"] or c["hourly"] != old["hourly"]:
        s.put("next", 0)
    if c["threshold"] < old["threshold"]:
        s.run(
            "update stories set media_attempt=0 where photo='' and score>=?",
            c["threshold"],
        )
    s.put("settings", c)


@app.post("/api/<action>")
def change(action):
    d = request.get_json()
    i = d.get("id")
    try:
        if action == "logout":
            session.clear()
        elif action == "password":
            require(
                check_password_hash(s.get("password"), d["current"])
                and len(d["password"]) >= 12
            )
            s.put("password", generate_password_hash(d["password"]))
            s.put("version", secrets.token_hex())
            session.clear()
        elif action == "settings":
            configure(d)
        elif action == "oauth":
            require(
                request.host.split(":")[0] == "127.0.0.1" and request.scheme == "http"
            )
            return dict(url=models.start(request.host_url + "auth/callback"))
        elif action == "disconnect":
            with models.token_lock:
                s.put("oauth", None)
                s.put("pending", None)
            c = s.cfg()
            if c["provider"] == "openai":
                c["provider"] = "off"
                s.put("settings", c)
        elif action == "test":
            c = s.cfg()
            require(c["provider"] != "off")
            if not models.generation.acquire(False):
                return (
                    dict(
                        error="Rédaction en cours. Réessayer à la fin de cet article."
                    ),
                    409,
                )
            try:
                start = time.monotonic()
                out = models.infer(c, "Réponds uniquement par OK.")
                require(bool(out.strip()))
                return dict(
                    message=f"Réponse reçue en {time.monotonic()-start:.1f} s · {out[:80]}"
                )
            except Exception as e:
                return dict(error="Test impossible · " + type(e).__name__), 400
            finally:
                models.generation.release()
        elif action == "feed":
            require(
                collect.web(d["url"]) and d["name"].strip() and d["category"].strip()
            )
            args = (
                d["url"],
                d["name"][:80],
                d["category"][:50],
                int(bool(d["active"])),
                s.now(),
            )
            if i:
                s.run(
                    'update feeds set url=?,name=?,category=?,active=?,due=?,etag=null,modified=null,fail=0,error="" where id=?',
                    *args,
                    i,
                )
            else:
                s.run(
                    "insert into feeds(url,name,category,active,due) values(?,?,?,?,?)",
                    *args,
                )
        elif action == "remove":
            s.run("delete from feeds where id=?", i)
        elif action == "toggle":
            s.run("update feeds set active=1-active,due=? where id=?", s.now(), i)
        elif action == "poll":
            s.run("update feeds set due=0 where id=? or ? is null", i, i)
        elif action == "save":
            s.run("update stories set saved=1-saved where id=?", i)
        elif action == "hide":
            s.run("update stories set hidden=1-hidden where id=?", i)
        elif action == "flash":
            s.run(
                "update stories set score=case when score=100 then 45 else 100 end,media_attempt=0 where id=?",
                i,
            )
        elif action == "retry":
            s.run(
                "update stories set summary='',model='',headline='',tries=0,retry=0,media_attempt=0 where id=?",
                i,
            )
        elif action == "edition":
            workers.edition("Édition spéciale", secrets.token_hex(8), 86400)
        else:
            abort(404)
    except (KeyError, ValueError, TypeError, s.sqlite3.IntegrityError):
        return dict(error="Valeur invalide ou flux déjà enregistré."), 400
    return dict(ok=True)


if __name__ == "__main__":
    boot()
    workers.start()
    radio.start()
    serve(
        app,
        host=os.getenv("ATLAS_BIND", "127.0.0.1"),
        port=int(os.getenv("PORT", "8787")),
        threads=8,
        max_request_body_size=65536,
    )
