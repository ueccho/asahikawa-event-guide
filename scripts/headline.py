#!/usr/bin/env python3
"""見出しページ（docs/headline/）の記事を、旭川経済新聞のRSSに合わせて入れ替える。AIは使わない。

- 見出し・リード・写真を docs/headline/ に保存する。変わりがなければ何も書かない
- RSSが読めないときは、前の記事をそのまま残す
- 24時間以上読めないままなら、1日1回だけ失敗にして、GitHubの失敗メールで知らせる
"""
import datetime
import email.utils
import hashlib
import json
import os
import pathlib
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "headline"
SKIP = ROOT / "data" / "headline_skip.txt"
STATUS = ROOT / "data" / "headline_status.json"
RSS = os.environ.get("HEADLINE_RSS", "https://asahikawa.keizai.biz/rss.xml")
MAX_ITEMS = 10
JST = datetime.timezone(datetime.timedelta(hours=9))
LINK_RE = re.compile(r"^https://asahikawa\.keizai\.biz/headline/(\d+)/?$")
IMG_RE = re.compile(os.environ.get("HEADLINE_IMG_RE", r"^https://images\.keizai\.biz/\S+$"))


def get(url, limit):
    last = None
    for n in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (asahikawa-event-guide headline)"})
            with urllib.request.urlopen(req, timeout=20) as r:
                body = r.read(limit + 1)
            if len(body) > limit:
                raise ValueError("大きすぎます")
            return body
        except Exception as e:  # 通信の失敗は種類を問わず、少し待ってやり直す
            last = e
            if n < 2:
                time.sleep(float(os.environ.get("HEADLINE_WAIT", "5")))
    raise RuntimeError(f"{url} を読めませんでした: {last}")


def clean(s):
    return re.sub(r"[ \t\r\n\u3000]+", " ", s or "").strip()


def image_ext(b):
    if b[:3] == b"\xff\xd8\xff":
        return "jpg"
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "webp"
    return None


def skips():
    if not SKIP.exists():
        return set()
    return {m.group(1) for line in SKIP.read_text(encoding="utf-8").splitlines()
            if (m := re.match(r"\s*(?:https://asahikawa\.keizai\.biz/headline/)?(\d+)", line))}


def parse(xml):
    items, skip = [], skips()
    for it in ET.fromstring(xml).iter("item"):
        m = LINK_RE.match(clean(it.findtext("link")))
        title = clean(it.findtext("title"))
        if not m or not title or m.group(1) in skip:
            continue
        lead = re.sub(r"(\s*#旭川経済新聞)+$", "", clean(it.findtext("description")))
        enc = it.find("enclosure")
        img = clean(enc.get("url")) if enc is not None else ""
        try:
            date = email.utils.parsedate_to_datetime(it.findtext("pubDate")).astimezone(JST).isoformat()
        except (TypeError, ValueError):
            date = ""
        items.append({"id": int(m.group(1)), "t": title, "l": lead, "date": date, "img": img})
        if len(items) == MAX_ITEMS:
            break
    return items


def photo(url):
    """写真を保存してファイル名を返す。取れなければ None（次の回にまた試す）"""
    if not IMG_RE.match(url):
        return None
    key = hashlib.sha256(url.encode()).hexdigest()[:16]
    for f in (OUT / "p").glob(key + ".*"):
        return f.name
    try:
        body = get(url, 5_000_000)
    except RuntimeError as e:
        print(f"::warning::写真を取れませんでした（記事は写真なしで出します）: {e}")
        return None
    ext = image_ext(body)
    if not ext:
        print(f"::warning::写真の形式がわかりません: {url}")
        return None
    (OUT / "p" / f"{key}.{ext}").write_bytes(body)
    return f"{key}.{ext}"


def write(path, data):
    text = json.dumps(data, ensure_ascii=False, indent=1) + "\n"
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return False
    path.write_text(text, encoding="utf-8")
    return True


def failed(reason):
    now = datetime.datetime.now(JST)
    st = json.loads(STATUS.read_text(encoding="utf-8")) if STATUS.exists() else {}
    since = st.get("failing_since") or now.isoformat(timespec="minutes")
    hours = (now - datetime.datetime.fromisoformat(since)).total_seconds() / 3600
    print(f"::warning::{reason}。前の記事をそのまま流します（{since} から）")
    today = now.strftime("%Y-%m-%d")
    alarm = hours >= 24 and st.get("told") != today
    new = {"failing_since": since}
    if alarm or st.get("told"):
        new["told"] = today if alarm else st["told"]
    write(STATUS, new)
    if alarm:
        print("::error::見出しページの記事が24時間以上、新しくなっていません。RSSが読めていません")
        return 1
    return 0


def main():
    (OUT / "p").mkdir(parents=True, exist_ok=True)
    try:
        items = parse(get(RSS, 3_000_000))
    except (RuntimeError, ET.ParseError) as e:
        return failed(str(e))
    if not items:
        return failed("RSSに記事が見つかりません")
    for i in items:
        i["img"] = photo(i["img"])
    logo = next((f.name for f in sorted(OUT.glob("logo.*")) if f.suffix in (".png", ".webp", ".svg")), None)
    changed = write(OUT / "news.json", {"logo": logo, "items": items})
    used = {i["img"] for i in items}
    for f in (OUT / "p").iterdir():
        if f.name not in used:
            f.unlink()
    write(STATUS, {})
    print("記事を入れ替えました" if changed else "変わりありません", [i["id"] for i in items])
    return 0


if __name__ == "__main__":
    sys.exit(main())
