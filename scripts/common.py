import json, re, unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JST = timezone(timedelta(hours=9))
EVENTS = ROOT / "docs" / "events.json"
KNOWN = ROOT / "data" / "known.json"
MARK_START = "<!-- event-json"
MARK_END = "event-json -->"

KINDS = {"event", "opening", "illumi", "program", "evergreen"}
REQUIRED = ["id", "kind", "title", "categories", "start", "end", "date_label", "meta", "description", "links", "source_url"]
CAT_NAMES = {"event": "イベント", "opening": "ニューオープン", "family": "子育て・親子",
             "music": "音楽イベント", "art": "アート・展示"}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def now_jst():
    return datetime.now(JST)


def load(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def norm(s):
    s = unicodedata.normalize("NFKC", s or "").lower()
    return re.sub(r"[\s　「」『』【】()（）〈〉・、。!！?？~〜\-ー]", "", s)


YEAR_RE = re.compile(r"(?<!\d)(20\d{2})\s*(?:年(?!度)|[/.\-／．])")
REIWA_RE = re.compile(r"令和\s*(\d{1,2})\s*年(?!度)")


def years_in(text):
    """元ページの日付の書き方（date_text）に書かれている年を取り出す。「令和8年度」のような年度は数えない"""
    t = unicodedata.normalize("NFKC", text or "")
    ys = {int(m) for m in YEAR_RE.findall(t)}
    ys |= {2018 + int(m) for m in REIWA_RE.findall(t)}
    return ys


def check_year(ev):
    """元ページに年が書いてあるのに、開始日・終了日の年と合わないものを見つける"""
    ys = years_in(ev.get("date_text"))
    if not ys:
        return []
    mine = {int(ev[k][:4]) for k in ("start", "end") if ev.get(k) and DATE_RE.match(ev[k])}
    if mine and not (ys & mine):
        return [f"元ページの日付は{'・'.join(str(y) for y in sorted(ys))}年なのに、開始日が{ev.get('start')}になっている"]
    return []


_T = r"(\d{1,2})\s*[:：]\s*(\d{2})"
_SEP = r"\s*[／/・、,，]\s*|\s+"
_TIME_FIXES = [
    # 開場17:30／開演18:30（区切りが・や、のもの）
    (re.compile(r"開場\s*" + _T + r"(?:" + _SEP + r")開演\s*" + _T), r"開場\1:\2／開演\3:\4"),
    # 17:30開場／18:30開演
    (re.compile(_T + r"\s*開場(?:" + _SEP + r")" + _T + r"\s*開演"), r"開場\1:\2／開演\3:\4"),
    # 18:30開演（17:30開場）
    (re.compile(_T + r"\s*開演\s*[（(]\s*" + _T + r"\s*開場\s*[）)]"), r"開場\3:\4／開演\1:\2"),
    # 開演18:30（開場17:30）
    (re.compile(r"開演\s*" + _T + r"\s*[（(]\s*開場\s*" + _T + r"\s*[）)]"), r"開場\3:\4／開演\1:\2"),
    # 17:30開場・18:30開演 などの逆順（開演が先）
    (re.compile(r"開演\s*" + _T + r"(?:" + _SEP + r")開場\s*" + _T), r"開場\3:\4／開演\1:\2"),
]


def normalize_meta(meta):
    """meta（時間 ｜ 会場 ｜ 料金）のうち、時間の部分の「開場・開演」の書き方を「開場17:30／開演18:30」にそろえる"""
    if not meta:
        return meta
    head, sep, rest = meta.partition("｜")
    h = head
    for pat, rep in _TIME_FIXES:
        h = pat.sub(rep, h)
    return h + sep + rest


def normalize(ev):
    """掲載前の整形（いまは時間の書き方だけ）。何度かけても同じ結果になる"""
    if ev.get("meta"):
        ev["meta"] = normalize_meta(ev["meta"])
    return ev


def validate(ev):
    """問題点のリストを返す（空なら合格）"""
    # 編集部が文章だけで追加したものは、出典のページがないことがある
    optional = {"links", "source_url"} if ev.get("by_editor") else set()
    errs = [f"{k} がない" for k in REQUIRED if not ev.get(k) and k not in optional]
    errs += check_year(ev)
    if ev.get("kind") and ev["kind"] not in KINDS:
        errs.append(f"kind が不正: {ev['kind']}")
    for k in ("start", "end", "open_date"):
        if ev.get(k) and not DATE_RE.match(ev[k]):
            errs.append(f"{k} の形式が不正: {ev[k]}")
    for d in ev.get("dates") or []:
        if not DATE_RE.match(d):
            errs.append(f"dates の形式が不正: {d}")
    if ev.get("start") and ev.get("end") and ev["end"] < ev["start"]:
        errs.append("end が start より前")
    if not re.match(r"^[a-z0-9][a-z0-9\-]*$", ev.get("id") or ""):
        errs.append("id は英小文字・数字・ハイフンのみ")
    for l in ev.get("links") or []:
        if not str(l.get("url", "")).startswith("http"):
            errs.append("links の url が不正")
    return errs


def extract_json(body):
    i, j = body.find(MARK_START), body.find(MARK_END)
    if i < 0 or j < 0:
        raise ValueError("Issue本文にイベントデータが見つかりません")
    chunk = body[i + len(MARK_START):j]
    chunk = chunk.strip().removeprefix("```json").removesuffix("```").strip()
    return json.loads(chunk)
