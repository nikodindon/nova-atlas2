"""Optional local broadcast. One long-lived encoder per Icecast connection."""

import os, random, subprocess, threading, time
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import store as s

TARGET = os.environ.get("ATLAS_ICECAST", "")
MUSIC = Path(os.environ.get("ATLAS_MUSIC", "music"))
PCM = ["-ar", "44100", "-ac", "2", "-f", "s16le"]
FF = ["ffmpeg", "-nostdin", "-v", "error"]
RATE = 44100 * 4
status = "En attente" if TARGET else "Sortie Icecast non configurée"


def script(c):
    rows = s.rows(
        """select source,headline,title,summary,body from stories where published>? and hidden=0 order by score desc,published desc limit 60""",
        s.now() - 43200,
    )
    lines = []
    sources = set()
    for r in rows:
        if r["source"] in sources:
            continue
        sources.add(r["source"])
        lines.append(
            (r["headline"] or r["title"]) + ". " + (r["summary"] or r["body"])[:500]
        )
        if len(lines) >= c["bulletin_count"]:
            break
    if not lines:
        return ""
    stamp = datetime.now(ZoneInfo(c["zone"])).strftime("%H heures %M")
    return (
        f"Nova Atlas. Il est {stamp}. Voici les titres. "
        + " ... ".join(lines)
        + " ... Fin du journal. À bientôt sur Nova Atlas."
    )


def bulletin(text):
    wav = subprocess.run(
        ["espeak-ng", "-v", "fr", "-s", "160", "--stdout", "--stdin"],
        input=text.encode(),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=True,
        timeout=40,
    ).stdout
    pcm = subprocess.run(
        FF + ["-i", "pipe:0", "-af", "loudnorm=I=-17:TP=-2:LRA=9"] + PCM + ["pipe:1"],
        input=wav,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=True,
        timeout=90,
    ).stdout
    if len(pcm) < RATE:
        raise ValueError("Bulletin trop court")
    return pcm


def tracks():
    if not MUSIC.is_dir():
        return []
    return [
        p
        for p in MUSIC.rglob("*")
        if p.suffix.lower() in {".mp3", ".flac", ".ogg", ".wav", ".m4a", ".opus"}
        and p.is_file()
        and p.resolve().is_relative_to(MUSIC.resolve())
    ]


def play(pipe, track):
    with subprocess.Popen(
        FF
        + [
            "-protocol_whitelist",
            "file,pipe",
            "-i",
            str(track),
            "-t",
            "900",
            "-af",
            "volume=0.65",
        ]
        + PCM
        + ["pipe:1"],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ) as reader:
        try:
            while chunk := reader.stdout.read(RATE):
                if not s.cfg()["broadcast"]:
                    return
                pipe.write(chunk)
            if reader.wait() != 0:
                raise ValueError("Piste illisible")
        finally:
            if reader.poll() is None:
                reader.kill()


def broadcast():
    global status
    playlist = []
    next_news = 0
    destination = (
        FF
        + ["-re"]
        + PCM
        + [
            "-i",
            "pipe:0",
            "-codec:a",
            "libmp3lame",
            "-b:a",
            "128k",
            "-content_type",
            "audio/mpeg",
            "-f",
            "mp3",
            TARGET,
        ]
    )
    with subprocess.Popen(
        destination,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as encoder:
        try:
            while (c := s.cfg())["broadcast"]:
                if time.monotonic() >= next_news:
                    text = script(c)
                    next_news = time.monotonic() + 60
                    if text:
                        try:
                            status = "Préparation du journal"
                            data = bulletin(text)
                            status = "Journal en cours"
                            for i in range(0, len(data), RATE):
                                if not s.cfg()["broadcast"]:
                                    return
                                encoder.stdin.write(data[i : i + RATE])
                            s.log("Radio", "Bulletin transmis")
                            next_news = time.monotonic() + c["bulletin_minutes"] * 60
                        except (
                            subprocess.SubprocessError,
                            FileNotFoundError,
                            ValueError,
                        ) as e:
                            s.log(
                                "Radio", "Synthèse indisponible · " + type(e).__name__
                            )
                if not playlist:
                    playlist = tracks()
                    random.shuffle(playlist)
                if playlist:
                    track = playlist.pop()
                    status = "Musique · " + track.stem
                    try:
                        play(encoder.stdin, track)
                    except ValueError:
                        s.log("Radio", "Piste ignorée")
                        time.sleep(1)
                else:
                    status = "Antenne ouverte · silence entre les bulletins"
                    encoder.stdin.write(bytes(RATE))
        finally:
            encoder.terminate()
            try:
                encoder.wait(timeout=4)
            except subprocess.TimeoutExpired:
                encoder.kill()


def loop():
    global status
    while True:
        if not s.cfg()["broadcast"]:
            status = "Arrêtée"
            time.sleep(3)
            continue
        try:
            broadcast()
        except Exception as e:
            status = "Reconnexion dans 20 s · " + type(e).__name__
            s.log("Radio", status)
            time.sleep(20)


def start():
    if TARGET.startswith(("icecast://", "icecasts://")):
        threading.Thread(target=loop, daemon=True).start()
