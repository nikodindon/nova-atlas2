import json
import threading
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import collect
import models
import store as s


def feed():
    c = s.cfg()
    if c["paused"]:
        return
    f = s.one(
        "select * from feeds where active=1 and due<=? order by due,id limit 1", s.now()
    )
    if f:
        collect.poll(f, c)


def media():
    c = s.cfg()
    if not c["images"]:
        return
    item = s.one(
        """select * from stories where hidden=0 and photo='' and media_attempt<? and published>? order by (score>=?) desc,score desc,published desc limit 1""",
        s.now() - 21600,
        s.now() - 86400,
        c["threshold"],
    )
    if item and (
        item["score"] >= c["threshold"]
        or item["candidate"]
        or not s.one(
            "select id from stories where photo!='' and published>?", s.now() - 21600
        )
    ):
        collect.picture(item)
    elif item:
        s.run("update stories set media_attempt=? where id=?", s.now(), item["id"])


def edition(name, key, window):
    items = s.rows(
        """select id,source,title,body,headline,summary,url,model from stories where hidden=0 and published>? order by score desc,published desc limit 60""",
        s.now() - window,
    )
    selected = []
    seen = set()
    for i in items:
        if i["source"] in seen:
            continue
        seen.add(i["source"])
        selected.append(i)
    for i in items:
        if i not in selected:
            selected.append(i)
    if selected:
        s.run(
            "insert or ignore into editions values(?,?,?,?)",
            key,
            s.now(),
            name,
            json.dumps(selected[:10]),
        )


def maintain():
    c = s.cfg()
    d = datetime.now(ZoneInfo(c["zone"]))
    hours = sorted(map(int, c["hours"].split(",")))
    for hour in reversed(hours):
        if d.hour >= hour:
            key = d.strftime("%Y%m%d") + f"{hour:02}"
            if not s.one("select id from editions where id=?", key):
                daily = hour == hours[-1]
                edition(
                    "Le bilan du jour" if daily else f"Le journal de {hour} h",
                    key,
                    86400 if daily else 43200,
                )
            break
    cutoff = s.now() - 86400 * c["days"]
    s.run("delete from stories where saved=0 and published<?", cutoff)
    for path in s.DATA.glob("*.webp"):
        if not s.one("select id from stories where id=?", path.stem):
            path.unlink(missing_ok=True)
    s.run("delete from editions where at<?", cutoff)
    for table in ("logs", "calls"):
        s.run(f"delete from {table} where at<?", s.now() - 604800)


def loop(fn, seconds):
    while True:
        try:
            fn()
        except Exception as e:
            s.log("Service", fn.__name__ + " · " + type(e).__name__)
        time.sleep(seconds)


def start():
    for fn, seconds in [(feed, 2), (media, 3), (models.work, 2), (maintain, 60)]:
        threading.Thread(target=loop, args=(fn, seconds), daemon=True).start()
