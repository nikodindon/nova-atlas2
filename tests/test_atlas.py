import os, io, json, tempfile, threading, unittest, gzip
from pathlib import Path
from unittest.mock import patch, MagicMock
from urllib.parse import urlsplit, parse_qs
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from PIL import Image
import store as s, app, collect, workers, models

RSS = b"""<rss xmlns:media="http://search.yahoo.com/mrss/"><channel><item><title>Alerte sur le climat</title><link>https://example.com/a</link><description><![CDATA[<script>bad()</script><b>Le vent souffle.</b>]]></description><media:thumbnail url="/image.jpg"/></item></channel></rss>"""
ANSWER = json.dumps(
    dict(
        title="Le vent se renforce",
        summary="Le vent souffle sur le littoral.",
        score=89,
    )
)


class Fixture(BaseHTTPRequestHandler):
    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["content-length"])))
        self.server.seen.append((self.path, self.headers.get("Authorization"), data))
        self.send_response(200)
        self.end_headers()
        if self.path.endswith("/responses"):
            for obj in [
                dict(type="response.output_text.delta", delta=ANSWER),
                dict(type="response.completed"),
            ]:
                self.wfile.write(("data: " + json.dumps(obj) + "\n\n").encode())
        else:
            self.wfile.write(
                json.dumps(dict(choices=[dict(message=dict(content=ANSWER))])).encode()
            )


class Atlas(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        s.DATA = Path(folder.name)
        with patch.dict(os.environ, ATLAS_PASSWORD="test-passphrase"):
            app.boot()
        self.c = app.app.test_client()
        self.f = s.one("select * from feeds where active=1")

    def login(self):
        self.c.get("/login")
        with self.c.session_transaction() as session:
            csrf = session["csrf"]
        assert (
            self.c.post(
                "/login", data=dict(password="test-passphrase", csrf=csrf)
            ).status_code
            == 302
        )
        with self.c.session_transaction() as session:
            self.headers = {"X-CSRF-Token": session["csrf"]}

    def seed(self):
        with patch.object(
            collect, "download", return_value=(RSS, {"ETag": "test"}, self.f["url"])
        ):
            collect.poll(self.f, s.cfg())
        return s.one("select * from stories")

    def test_private(self):
        assert self.c.get("/api/news").status_code == 401
        self.login()
        assert self.c.post("/api/poll", json={}).status_code == 403
        assert (
            self.c.post(
                "/api/settings", headers=self.headers, json=s.cfg() | dict(hourly=0)
            ).status_code
            == 400
        )
        assert (
            self.c.post(
                "/api/settings",
                headers=self.headers,
                json=s.cfg() | dict(proxy_key="secret-marker"),
            ).status_code
            == 200
        )
        assert b"secret-marker" not in self.c.get("/api/admin").data

    def test_atom(self):
        rows = list(
            collect.parse(
                b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><link rel="self" href="/self"/><link href="/article"/><title>News</title><updated>2025-01-01T00:00:00Z</updated></entry></feed>',
                "https://example.com",
            )
        )
        assert rows[0][0] == "https://example.com/article" and rows[0][3] == 1735689600

    def test_rss_dedup(self):
        row = self.seed()
        self.seed()
        assert row["score"] == 90 and row["body"] == "Le vent souffle."
        assert row["candidate"] == "https://example.com/image.jpg"
        assert len(s.rows("select * from stories")) == 1
        f = s.one("select * from feeds where id=?", self.f["id"])
        with patch.object(
            collect, "download", return_value=(None, {}, f["url"])
        ) as get:
            collect.poll(f, s.cfg())
        assert get.call_args.args[1] == {"If-None-Match": "test"}

    def test_bad_feed(self):
        with patch.object(collect, "download", side_effect=TimeoutError):
            collect.poll(self.f, s.cfg())
        f = s.one("select * from feeds where id=?", self.f["id"])
        assert f["fail"] == 1 and f["due"] >= f["last"] + 600

    def test_private_network(self):
        with self.assertRaises(ValueError):
            collect.download("http://127.0.0.1/")
        assert not collect.web("file:///etc/hosts")

    def test_gzip(self):
        pool = MagicMock()
        r = pool.return_value.urlopen.return_value.__enter__.return_value
        r.status = 200
        r.headers = {"Content-Encoding": "gzip"}
        r.stream.return_value = [gzip.compress(RSS)]
        with patch.object(collect.urllib3, "HTTPSConnectionPool", pool):
            assert collect.download("https://8.8.8.8/")[0] == RSS
            with self.assertRaises(ValueError):
                collect.download("https://8.8.8.8/", cap=16)

    def test_auto_image(self):
        item = self.seed()
        buf = io.BytesIO()
        Image.new("RGB", (800, 480)).save(buf, "JPEG")
        responses = [
            TimeoutError(),
            (b'<meta property="og:image" content="/cover">', {}, item["url"]),
            (buf.getvalue(), {}, ""),
        ]
        with patch.object(collect, "download", side_effect=responses):
            workers.media()
        assert (
            s.one("select photo from stories")["photo"] == "https://example.com/cover"
        )
        self.login()
        with self.c.get("/image/1") as resp:
            assert resp.status_code == 200 and Image.open(
                io.BytesIO(resp.data)
            ).size == (800, 480)

    def test_capacity(self):
        c = s.cfg() | dict(provider="local", hourly=2, duty=50)
        assert models.delay(c, 1000) == 2000
        self.seed()
        s.run("insert into calls values(?,?,?,?)", s.now(), "local · local", 5400, 1)
        assert (
            collect.cadence(c) == 900
            and collect.cadence(c | dict(adaptive=False)) == 300
        )

    def test_failed_answer(self):
        self.seed()
        s.put("settings", s.cfg() | dict(provider="local"))
        with patch.object(
            models, "infer", return_value=ANSWER.replace("vent", "vent 432")
        ):
            models.work()
        row = s.one("select * from stories")
        assert (
            row["tries"] == 1
            and not row["summary"]
            and row["title"].startswith("Alerte")
        )

    def test_edition(self):
        self.seed()
        for _ in range(2):
            workers.edition("Test", "slot", 86400)
        assert len(s.rows("select * from editions")) == 1
        s.run("update stories set published=1,saved=1")
        workers.maintain()
        assert s.one("select id from stories")

    def test_providers(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Fixture)
        server.seen = []
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_port}/v1"
        self.seed()
        for p in ["local", "proxy"]:
            app.configure(
                s.cfg()
                | dict(provider=p, local_url=base, proxy_url=base, proxy_key="test")
            )
            s.run("update stories set summary=''")
            models.work()
            assert s.one("select summary from stories")["summary"].startswith("Le vent")
        assert server.seen[0][1] is None and server.seen[1][1] == "Bearer test"
        with patch.object(models, "API", base), patch.object(
            models, "token", return_value="mock"
        ):
            assert models.infer(s.cfg() | dict(provider="openai"), "Hello") == ANSWER
        assert server.seen[2][2]["store"] == False and server.seen[2][2]["stream"]

    def test_oauth(self):
        url = models.start("http://127.0.0.1:8787/auth/callback")
        q = parse_qs(urlsplit(url).query)
        assert q["code_challenge_method"] == ["S256"]
        with self.assertRaises(ValueError):
            models.finish({"state": "wrong"})
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        claims = dict(
            iss=models.ISSUER,
            aud="test",
            exp=s.now() + 300,
            iat=s.now(),
            nonce=q["nonce"][0],
            sub="owner",
        )
        t = dict(
            scope=models.SCOPE,
            expires=0,
            refresh_token="r",
            access_token="a",
            id_token=jwt.encode(claims, key, algorithm="RS256"),
        )
        with patch.object(models, "exchange", return_value=t), patch.object(
            jwt, "PyJWKClient"
        ) as client:
            client.return_value.get_signing_key_from_jwt.return_value.key = (
                key.public_key()
            )
            models.finish(dict(state=q["state"][0], client_id="test", code="example"))
        with patch.object(
            models,
            "exchange",
            return_value=dict(
                expires=s.now() + 500, refresh_token="new", access_token="new-token"
            ),
        ):
            assert (
                models.token() == "new-token"
                and s.get("oauth")["refresh_token"] == "new"
            )
        assert "client_id=test" in models.start("http://127.0.0.1:8787/auth/callback")


class RadioTest(unittest.TestCase):
    def test_playlist_pcm(self):
        import radio, subprocess, shutil

        if not shutil.which("ffmpeg"):
            self.skipTest("ffmpeg absent")
        with tempfile.TemporaryDirectory() as root, patch.object(
            radio, "MUSIC", Path(root)
        ), patch.object(s, "cfg", return_value={"broadcast": True}):
            path = Path(root) / "sample.wav"
            subprocess.run(
                [
                    "ffmpeg",
                    "-loglevel",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "sine=frequency=500:duration=1",
                    str(path),
                ],
                check=True,
            )
            pcm = io.BytesIO()
            radio.play(pcm, radio.tracks()[0])
            assert len(pcm.getvalue()) == radio.RATE
