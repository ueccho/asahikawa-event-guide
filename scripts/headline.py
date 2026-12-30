#!/usr/bin/env python3
"""旭川経済新聞サイネージ（docs/headline/）の記事を、旭川経済新聞のRSSに合わせて入れ替える。AIは使わない。

- 見出し・リード・写真を docs/headline/ に保存する。変わりがなければ何も書かない
- 写真の提供元（「写真提供＝〇〇」や©）は、記事ページの写真の説明から読み取って一緒に保存する
- 流す件数は data/headline_count.txt の数字。RSSは最新10件までなので、足りない分は記事一覧と記事ページから補う
  （一度読んだ記事は news.json に残っているものを使い、読み直さない）
- RSSが読めないときは、前の記事をそのまま残す
- 24時間以上読めないままなら、1日1回だけ失敗にして、GitHubの失敗メールで知らせる
"""
import datetime
import email.utils
import hashlib
import html
import json
import os
import pathlib
import re
import struct
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "headline"
SKIP = ROOT / "data" / "headline_skip.txt"
STATUS = ROOT / "data" / "headline_status.json"
RSS = os.environ.get("HEADLINE_RSS", "https://asahikawa.keizai.biz/rss.xml")
ARCHIVE = os.environ.get("HEADLINE_ARCHIVE", "https://asahikawa.keizai.biz/headline/archives/{}/")
ARTICLE = os.environ.get("HEADLINE_ARTICLE", "https://asahikawa.keizai.biz/headline/{}/")
COUNT = ROOT / "data" / "headline_count.txt"
DEFAULT_COUNT, MAX_COUNT = 20, 60
JST = datetime.timezone(datetime.timedelta(hours=9))
LINK_RE = re.compile(r"^https://asahikawa\.keizai\.biz/headline/(\d+)/?$")
IMG_RE = re.compile(os.environ.get("HEADLINE_IMG_RE", r"^https://images\.keizai\.biz/\S+/headline/\S+$"))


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


def count():
    """流す件数。数字が読めないときは20件にする"""
    text = COUNT.read_text(encoding="utf-8") if COUNT.exists() else ""
    m = re.search(r"^\s*(\d+)", text.translate(str.maketrans("０１２３４５６７８９", "0123456789")), re.M)
    if not m:
        print(f"::warning::data/headline_count.txt に数字がないので、{DEFAULT_COUNT}件にします")
        return DEFAULT_COUNT
    n = min(MAX_COUNT, max(1, int(m.group(1))))
    if n != int(m.group(1)):
        print(f"::warning::件数は1〜{MAX_COUNT}です。{n}件にします")
    return n


def strip_tag(s):
    return re.sub(r"(\s*#旭川経済新聞)+$", "", clean(s))


def archive_ids(page):
    """記事一覧のページから、本体の一覧の番号だけを取る（横のランキングなどは入れない）"""
    ids = []
    for m in re.finditer(r"/headline/(\d+)/", page):
        i = int(m.group(1))
        if ids and i >= ids[-1]:
            if i == ids[-1]:
                continue
            break
        ids.append(i)
    return ids


def meta(page, prop):
    m = re.search(r'<meta[^>]+property="%s"[^>]+content="([^"]*)"' % re.escape(prop), page)
    return clean(html.unescape(m.group(1))) if m else ""


def credit(page, i):
    """写真の説明から、提供元と©の表記だけを取り出す（なければ空）"""
    at = page.find('id="mainImage"')
    m = re.search(r"<h2[^>]*>(.*?)</h2>", page[at:at + 5000], re.S) if at >= 0 else None
    if not m:
        print(f"::warning::記事 {i} の写真の説明が見つかりません。提供元の表記があるか確認してください")
        return ""
    cap = clean(html.unescape(re.sub(r"<[^>]+>", "", m.group(1))))
    out = []
    c = re.search(r"(?:©|\([Cc]\)|（[CcＣ]）).*?(?=（(?!C|c|Ｃ)|$)", cap)
    if c:
        out.append(clean(c.group(0)))
    out += [clean(x) for x in re.findall(r"[（(]([^（）()]*(?:提供|撮影)\s*[＝=:：][^（）()]*)[）)]", cap)]
    return " ".join(out)


def small(url):
    """記事ページの大きい写真（〇〇_photo.jpg）の名前を、RSSの小さい写真の名前に直す"""
    return re.sub(r"_photo(\.\w+)$", r"\1", url)


def page_of(i):
    return get(ARTICLE.format(i), 5_000_000).decode("utf-8", "replace")


def article(i):
    page = page_of(i)
    title = meta(page, "og:title")
    if not title:
        raise RuntimeError(f"記事 {i} の見出しが見つかりません")
    d = re.search(r"<time[^>]*>\s*(\d{4})\.(\d{1,2})\.(\d{1,2})", page)
    big = meta(page, "og:image")
    return {"id": i, "t": title, "l": strip_tag(meta(page, "og:description")),
            "date": "%04d-%02d-%02d" % tuple(map(int, d.groups())) if d else "",
            "src": small(big), "big": big, "c": credit(page, i)}


def older(items, want, saved):
    """RSSより古い記事を、要る件数まで足す。読めないものがあっても、読めた分で出す"""
    skip, have, out, page = skips(), {i["id"] for i in items}, [], 1
    floor = min(have)
    while len(items) + len(out) < want and page <= 8:
        try:
            ids = archive_ids(get(ARCHIVE.format(page), 5_000_000).decode("utf-8", "replace"))
        except RuntimeError as e:
            print(f"::warning::記事一覧を読めませんでした: {e}")
            # 一覧が読めないときは、前に読んだ記事でつなぐ
            out += [saved[i] for i in sorted(saved, reverse=True) if i < floor and i not in have and str(i) not in skip]
            break
        if not ids:
            break
        for i in ids:
            if len(items) + len(out) >= want:
                break
            if i in have or i >= floor or str(i) in skip:
                continue
            have.add(i)
            if i in saved:
                out.append(saved[i])
                continue
            try:
                out.append(article(i))
                time.sleep(float(os.environ.get("HEADLINE_WAIT", "1")))
            except RuntimeError as e:
                print(f"::warning::{e}")
        page += 1
    return (items + out)[:want]


def parse(xml):
    items, skip = [], skips()
    for it in ET.fromstring(xml).iter("item"):
        m = LINK_RE.match(clean(it.findtext("link")))
        title = clean(it.findtext("title"))
        if not m or not title or m.group(1) in skip:
            continue
        lead = strip_tag(it.findtext("description"))
        enc = it.find("enclosure")
        img = clean(enc.get("url")) if enc is not None else ""
        try:
            date = email.utils.parsedate_to_datetime(it.findtext("pubDate")).astimezone(JST).isoformat()
        except (TypeError, ValueError):
            date = ""
        items.append({"id": int(m.group(1)), "t": title, "l": lead, "date": date, "src": img})
    return items


def image_size(b):
    """写真の横と縦（ピクセル）。読めなければ 4:3 とみなす"""
    try:
        if b[:2] == b"\xff\xd8":
            i = 2
            while i < len(b) - 9:
                if b[i] != 0xFF:
                    i += 1
                    continue
                m = b[i + 1]
                if m == 0xFF:
                    i += 1
                elif 0xC0 <= m <= 0xCF and m not in (0xC4, 0xC8, 0xCC):
                    h, w = struct.unpack(">HH", b[i + 5:i + 9])
                    return (w, h) if w and h else (4, 3)
                elif m == 0x01 or 0xD0 <= m <= 0xD9:
                    i += 2
                else:
                    i += 2 + struct.unpack(">H", b[i + 2:i + 4])[0]
        elif b[:8] == b"\x89PNG\r\n\x1a\n":
            return struct.unpack(">II", b[16:24])
        elif b[12:16] == b"VP8X":
            return (1 + int.from_bytes(b[24:27], "little"), 1 + int.from_bytes(b[27:30], "little"))
        elif b[12:16] == b"VP8 ":
            w, h = struct.unpack("<HH", b[26:30])
            return (w & 0x3FFF, h & 0x3FFF)
    except (struct.error, IndexError):
        pass
    return (4, 3)


def photo(url):
    """写真を保存して（ファイル名, 横, 縦）を返す。取れなければ None"""
    if not url or not IMG_RE.match(url):
        return None
    key = hashlib.sha256(url.encode()).hexdigest()[:16]
    for f in (OUT / "p").glob(key + ".*"):
        return (f.name, *image_size(f.read_bytes()))
    try:
        body = get(url, 5_000_000)
    except RuntimeError as e:
        print(f"::warning::写真を取れませんでした: {e}")
        return None
    ext = image_ext(body)
    if not ext:
        print(f"::warning::写真の形式がわかりません: {url}")
        return None
    (OUT / "p" / f"{key}.{ext}").write_bytes(body)
    return (f"{key}.{ext}", *image_size(body))


PIC = ("img", "w", "h", "c")


def add_photo(i, old):
    """写真と提供元の表記をそろえる。前に読んだ記事で、写真が変わっていなければ読み直さない"""
    if "img" in i:
        return
    if old and old["src"] == i["src"]:
        i.update({k: old[k] for k in PIC})
        return
    i.update(img=None, w=4, h=3, c="")
    if not i["src"]:
        return
    if "big" not in i:
        try:
            page = page_of(i["id"])
            i["big"], i["c"] = meta(page, "og:image"), credit(page, i["id"])
            time.sleep(float(os.environ.get("HEADLINE_WAIT", "1")))
        except RuntimeError as e:
            # 提供元がわからないまま写真を出さない。次の回にまた読む
            print(f"::warning::提供元の表記を読めないので、今回は写真を替えません: {e}")
            if old:
                i.update({k: old[k] for k in PIC}, src=old["src"])
            return
    # 大きい写真が別物だったり取れなかったりしたら、小さい写真を使う
    got = (photo(i["big"]) if small(i["big"]) == i["src"] else None) or photo(i["src"])
    if got:
        i["img"], i["w"], i["h"] = got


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
        print("::error::サイネージの記事が24時間以上、新しくなっていません。RSSが読めていません")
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
    try:
        saved = {n["id"]: n for n in json.loads((OUT / "news.json").read_text(encoding="utf-8"))["items"]}
    except (OSError, ValueError, KeyError):
        saved = {}
    # 写真を取り損ねた記事は、記事ページから読み直す
    saved = {i: n for i, n in saved.items()
             if n.get("img") and {"src", *PIC} <= n.keys() and (OUT / "p" / n["img"]).exists()}
    want = count()
    items = items[:want]
    if len(items) < want:
        items = older(items, want, saved)
    for i in items:
        i["c"] = i.get("c", "")
        add_photo(i, saved.get(i["id"]))
        i.pop("big", None)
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
