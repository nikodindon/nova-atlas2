import io
import ipaddress
import re
import socket
import time
import warnings
import zlib
from datetime import datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlsplit, urlunsplit

import urllib3
from lxml import etree, html
from PIL import Image, ImageOps

import store as s


def web(url):
    try:
        p = urlsplit(url)
        return bool(
            p.scheme in ("http", "https")
            and p.hostname
            and not p.username
            and not re.search(r"[\s\\\x00-\x1f]", url)
            and p.port in (None, 80, 443)
            and len(url) < 3000
        )
    except ValueError:
        return False


def download(url, headers=None, cap=3000000):
    # Pin each hop to the validated IP, preserving SNI and certificate checks.
    for _ in range(5):
        if not web(url):
            raise ValueError("Adresse non admise")
        p = urlsplit(url)
        host = p.hostname.encode("idna").decode()
        tls = p.scheme == "https"
        port = p.port or (443 if tls else 80)
        ips = [r[4][0] for r in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)]
        if any(
            not ipaddress.ip_address(i).is_global
            or ipaddress.ip_address(i).is_multicast
            for i in ips
        ):
            raise ValueError("Réseau privé")
        ip = sorted(ips, key=lambda x: ":" in x)[0]
        pool = (
            urllib3.HTTPSConnectionPool(
                ip, port, server_hostname=host, assert_hostname=host
            )
            if tls
            else urllib3.HTTPConnectionPool(ip, port)
        )
        try:
            with pool.urlopen(
                "GET",
                urlunsplit(("", "", p.path or "/", p.query, "")),
                headers={
                    "Host": host,
                    "User-Agent": "NovaAtlas/2.0 RSS reader",
                    "Accept-Encoding": "identity",
                    **(headers or {}),
                },
                preload_content=False,
                redirect=False,
                retries=False,
                timeout=urllib3.Timeout(connect=4, read=7),
            ) as r:
                if r.status in (301, 302, 303, 307, 308):
                    url = urljoin(url, r.headers["Location"])
                    headers = None
                    continue
                if r.status == 304:
                    return None, r.headers, url
                if r.status != 200:
                    raise ValueError("HTTP " + str(r.status))
                encoding = r.headers.get("Content-Encoding", "identity").lower()
                if encoding not in ("gzip", "identity"):
                    raise ValueError("Compression inattendue")
                start = time.monotonic()
                buf = bytearray()
                for chunk in r.stream(32768, decode_content=False):
                    buf.extend(chunk)
                    if len(buf) > cap or time.monotonic() - start > 16:
                        raise ValueError("Limite dépassée")
                if encoding == "gzip" or buf[:2] == b"\x1f\x8b":
                    decoder = zlib.decompressobj(31)
                    buf = decoder.decompress(buf, cap + 1)
                    if len(buf) > cap or not decoder.eof:
                        raise ValueError("Flux compressé invalide ou trop grand")
                return bytes(buf), r.headers, url
        finally:
            pool.close()
    raise ValueError("Redirections")


def clean(t):
    if not t.strip():
        return ""
    try:
        doc = html.fromstring(t)
        for n in doc.xpath("//script|//style"):
            n.drop_tree()
        return " ".join(doc.text_content().split())
    except (ValueError, etree.Error):
        return " ".join(t.split())


def date(t):
    for parser in (parsedate_to_datetime, datetime.fromisoformat):
        try:
            return min(s.now(), int(parser(t).timestamp()))
        except (ValueError, TypeError, OverflowError, OSError):
            pass
    return s.now()


def parse(raw, base):
    root = etree.fromstring(
        raw, etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
    )
    if etree.QName(root).localname.lower() not in ("rss", "rdf", "feed"):
        raise ValueError("Flux inconnu")
    for item in root.xpath('//*[local-name()="item" or local-name()="entry"]')[:100]:

        def val(*names):
            return next(
                (
                    "".join(c.itertext()).strip()
                    for c in item
                    if isinstance(c.tag, str)
                    and etree.QName(c).localname in names
                    and (c.text or len(c))
                ),
                "",
            )

        link = next(
            (
                c.get("href") or c.text
                for c in item.xpath('./*[local-name()="link"]')
                if c.get("rel", "alternate") == "alternate"
                and (c.get("href") or c.text)
            ),
            None,
        )
        title = clean(val("title"))[:400]
        if not title or not link:
            continue
        url = urljoin(base, link.strip()).split("#")[0]
        if not web(url):
            continue
        body = val("description", "summary", "content", "encoded")
        img = next(
            (
                c.get("url")
                for c in item.xpath(".//*[@url]")
                if etree.QName(c).localname == "thumbnail"
                or c.get("medium") == "image"
                or c.get("type", "").startswith("image/")
                or re.search(
                    r"\.(jpg|webp|png|jpeg)(\?|$)", c.get("url"), re.IGNORECASE
                )
            ),
            None,
        )
        if not img:
            match = re.search(r"""<img[^>]*?src=["']([^"']+)""", body, re.IGNORECASE)
            if match:
                img = match[1]
        yield url, title, clean(body)[:4500], date(
            val("pubDate", "published", "updated", "date")
        ), (urljoin(url, img) if img else "")


def cadence(c):
    """Slow polling only when the backlog exceeds an hour of measured capacity."""
    base = c["interval"]
    if not c["adaptive"] or c["provider"] == "off":
        return base
    last = s.one(
        "select avg(seconds) latency from (select seconds from calls where model=? order by at desc limit 10)",
        c["provider"] + " · " + c[c["provider"] + "_model"],
    )
    seconds = max(3600 / c["hourly"], (last["latency"] or 0) * 100 / c["duty"])
    backlog = s.one(
        "select count(*) n from stories where hidden=0 and summary='' and tries<3 and published>?",
        s.now() - 86400,
    )["n"]
    return int(base * min(3, max(1, backlog * seconds / 3600)))


def poll(f, c):
    try:
        headers = {
            k: f[v]
            for k, v in [("If-None-Match", "etag"), ("If-Modified-Since", "modified")]
            if f[v]
        }
        raw, h, base = download(f["url"], headers)
        interval = cadence(c)
        items = [] if raw is None else list(parse(raw, base))
        n = 0
        with s.db() as db:
            if not db.execute(
                "select 1 from feeds where id=? and url=? and active=1",
                (f["id"], f["url"]),
            ).fetchone():
                return
            for url, title, body, pub, img in sorted(items, key=lambda i: -i[3])[:25]:
                if pub < s.now() - 86400 * c["days"]:
                    continue
                flash = any(
                    k.strip() and k.strip().casefold() in title.casefold()
                    for k in c["keywords"].split(",")
                )
                n += db.execute(
                    "insert or ignore into stories(url,source,category,title,body,published,arrival,candidate,score) values(?,?,?,?,?,?,?,?,?)",
                    (
                        url,
                        f["name"],
                        f["category"],
                        title,
                        body,
                        pub,
                        s.now(),
                        img,
                        90 if flash else 45,
                    ),
                ).rowcount
            db.execute(
                "update feeds set due=?,last=?,fail=0,error='',total=total+?,etag=?,modified=? where id=? and url=?",
                (
                    s.now() + interval,
                    s.now(),
                    n,
                    h.get("ETag", f["etag"] if raw is None else None),
                    h.get("Last-Modified", f["modified"] if raw is None else None),
                    f["id"],
                    f["url"],
                ),
            )
        if n:
            s.log("Flux", f"{f['name']} · +{n}")
    except Exception as e:
        err = str(e) if type(e) == ValueError else type(e).__name__
        s.run(
            "update feeds set last=?,due=?,fail=fail+1,error=? where id=? and url=?",
            s.now(),
            s.now() + min(7200, c["interval"] * 2 ** min(6, f["fail"] + 1)),
            err[:80],
            f["id"],
            f["url"],
        )
        s.log("Flux", f["name"] + " · " + err)


def picture(story):
    def candidates():
        if story["candidate"]:
            yield story["candidate"]
        raw, _, url = download(story["url"])
        doc = html.fromstring(raw)
        for path in (
            '//meta[@property="og:image"]/@content',
            '//meta[@name="twitter:image"]/@content',
            "//article//img/@src",
        ):
            for x in doc.xpath(path)[:1]:
                yield urljoin(url, x)

    try:
        for src in candidates():
            try:
                data, _, _ = download(src, cap=8000000)
                with warnings.catch_warnings():
                    warnings.simplefilter("error", Image.DecompressionBombWarning)
                    with Image.open(
                        io.BytesIO(data), formats=["JPEG", "PNG", "WEBP"]
                    ) as im:
                        if (
                            im.width < 400
                            or im.height < 200
                            or im.width * im.height > 20000000
                        ):
                            continue
                        im.thumbnail((1440, 1000))
                        out = io.BytesIO()
                        ImageOps.exif_transpose(im).convert("RGB").save(
                            out, "WEBP", quality=84
                        )
                dest = s.DATA / f"{story['id']}.webp"
                tmp = dest.with_suffix(".tmp")
                tmp.write_bytes(out.getvalue())
                tmp.replace(dest)
                s.run(
                    "update stories set photo=?,media_attempt=1 where id=?",
                    src,
                    story["id"],
                )
                return
            except Exception:
                continue
    except Exception:
        pass
    s.run("update stories set media_attempt=? where id=?", s.now(), story["id"])
    s.log("Images", f"Article {story['id']} · aucun visuel exploitable")
