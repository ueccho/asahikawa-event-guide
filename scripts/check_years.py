"""掲載中のイベントについて、出典ページに書いてある日付の年と、登録してある年が合っているかを調べる。
AIは使わない。結果は画面（Actionsの実行結果の要約）に出すだけで、データは変更しない。"""
import datetime as _dt, functools, html, os, re, subprocess, sys, tempfile, unicodedata, urllib.request
from concurrent.futures import ThreadPoolExecutor
from common import *

UA = "Mozilla/5.0 (compatible; asahikawa-event-guide-check/1.0)"
FULL = re.compile(r"(?<!\d)(20\d{2})\s*[年/.\-]\s*(\d{1,2})\s*[月/.\-]\s*(\d{1,2})(?!\d)")
REIWA = re.compile(r"令和\s*(\d{1,2})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日")


def pdf_text(raw):
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(raw)
        f.flush()
        r = subprocess.run(["pdftotext", "-layout", f.name, "-"], capture_output=True, timeout=60)
    if r.returncode != 0:
        raise ValueError("PDFを読めませんでした（手で確認してください）")
    return unicodedata.normalize("NFKC", r.stdout.decode("utf-8", errors="replace"))


@functools.lru_cache(maxsize=None)
def page_text(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ja"})
    with urllib.request.urlopen(req, timeout=25) as r:
        ctype = r.headers.get("Content-Type", "")
        raw = r.read(3_000_000)
    if "pdf" in ctype.lower() or raw[:4] == b"%PDF":
        return pdf_text(raw), ""
    m = re.search(r"charset=([\w\-]+)", ctype, re.I) or re.search(rb"charset=[\"']?([\w\-]+)", raw[:3000], re.I)
    enc = (m.group(1).decode() if isinstance(m.group(1), bytes) else m.group(1)) if m else "utf-8"
    try:
        t = raw.decode(enc, errors="replace")
    except LookupError:
        t = raw.decode("utf-8", errors="replace")
    raw_html = t
    t = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", " ", t)
    t = re.sub(r"(?s)<[^>]+>", " ", t)
    return unicodedata.normalize("NFKC", html.unescape(t)), raw_html


def dates_with_year(text):
    out = {(int(y), int(m), int(d)) for y, m, d in FULL.findall(text)}
    out |= {(2018 + int(n), int(m), int(d)) for n, m, d in REIWA.findall(text)}
    return out


META_PUB = re.compile(r"(?:article:published_time|datePublished|pubdate|date\.created|DC\.date\.issued)[^0-9]{0,40}(20\d{2})-(\d{2})-(\d{2})", re.I)
META_MOD = re.compile(r"(?:article:modified_time|dateModified|og:updated_time|date\.modified|DC\.date\.modified)[^0-9]{0,40}(20\d{2})-(\d{2})-(\d{2})", re.I)
LABEL_PUB = re.compile(r"(?:投稿日|公開日|掲載日|発行日|作成日|Posted|Published)\s*[:：]?\s*(?:(20\d{2})|令和\s*(\d{1,2}))\s*[年/.\-]\s*(\d{1,2})\s*[月/.\-]\s*(\d{1,2})")
LABEL_MOD = re.compile(r"(?:更新日|最終更新日|最終更新|ページ更新日|Updated|Modified)\s*[:：]?\s*(?:(20\d{2})|令和\s*(\d{1,2}))\s*[年/.\-]\s*(\d{1,2})\s*[月/.\-]\s*(\d{1,2})")


def _mk(y, m, d):
    try:
        return _dt.date(int(y), int(m), int(d))
    except ValueError:
        return None


def post_date(text, raw_html):
    """ページの投稿日（なければ更新日）を返す。(date, 'posted'|'updated') か None。今日より未来の日付は無視。"""
    today = _dt.date.today()
    for kind, meta, label in (("posted", META_PUB, LABEL_PUB), ("updated", META_MOD, LABEL_MOD)):
        cands = []
        for y, m, d in meta.findall(raw_html):
            cands.append(_mk(y, m, d))
        for y, n, m, d in label.findall(text):
            cands.append(_mk(y or 2018 + int(n), m, d))
        cands = [c for c in cands if c and c <= today + _dt.timedelta(days=1)]
        if cands:
            return min(cands), kind
    return None


def guess_year(ref, m, d):
    """投稿日の少し前〜先で、月日 m/d にいちばん近い年。投稿日の30日前までは「同じ年のイベント」と見なす。"""
    for y in (ref.year - 1, ref.year, ref.year + 1):
        c = _mk(y, m, d)
        if c and c >= ref - _dt.timedelta(days=30):
            return y
    return None


def judge_by_post(ev, text, raw_html):
    pd = post_date(text, raw_html)
    if not pd:
        return None
    ref, kind = pd
    if (_dt.date.today() - ref).days > 200:
        return None  # 古いページは使い回しの可能性が高く、投稿日が当てにならない
    s = ev["start"]
    sy, sm, sd = int(s[:4]), int(s[5:7]), int(s[8:10])
    g = guess_year(ref, sm, sd)
    label = "投稿日" if kind == "posted" else "更新日"
    if g is None:
        return None
    if g == sy:
        return "OK~", f"ページの{label}（{ref.year}/{ref.month:02d}/{ref.day:02d}）から見て{sy}年で合っている（目安）"
    return "NG~", f"ページの{label}は{ref.year}/{ref.month:02d}/{ref.day:02d}。そこから見ると{g}年のはずだが、登録は{sy}年（目安）"


WD = "月火水木金土日"
WD_RE = re.compile(r"(\d{1,2})\s*[月/]\s*(\d{1,2})\s*日?\s*[(（\[]\s*([月火水木金土日])")


def judge_by_weekday(ev, text):
    """ページの「12月12日（土）」の曜日と、登録した日付の曜日を比べる。年が書いてなくても使える。"""
    s = ev["start"]
    sy, sm, sd = int(s[:4]), int(s[5:7]), int(s[8:10])
    d = _mk(sy, sm, sd)
    if not d:
        return None
    ws = {w for (m, dd, w) in WD_RE.findall(text) if (int(m), int(dd)) == (sm, sd)}
    if not ws:
        return None
    mine = WD[d.weekday()]
    if mine in ws:
        return "OK~", f"ページの「{sm}月{sd}日（{mine}）」と曜日が合っている（目安）"
    return "NG", f"ページでは{sm}月{sd}日が{'・'.join(sorted(ws))}曜日。登録の{s}は{mine}曜日"


def judge(ev, text, raw_html=""):
    """('NG'|'OK'|'?', 説明)"""
    s = ev["start"]
    sy, sm, sd = int(s[:4]), int(s[5:7]), int(s[8:10])
    found = dates_with_year(text)
    same = {y for (y, m, d) in found if (m, d) == (sm, sd)}
    if sy in same:
        return "OK", f"ページに{sy}年{sm}月{sd}日の記載あり"
    if same:
        ys = "・".join(f"{y}年" for y in sorted(same))
        return "NG", f"ページには{ys}{sm}月{sd}日と書いてある（登録は{s}）"
    by_wd = judge_by_weekday(ev, text)
    if by_wd:
        return by_wd
    by_post = judge_by_post(ev, text, raw_html)
    if by_post:
        return by_post
    return "?", "ページに、年つきの月日も投稿日も見つからない（年の確認はできませんでした）"


def check(ev):
    url = ev.get("source_url") or ""
    if not url.startswith("http"):
        return ev, "?", "出典URLがありません"
    try:
        text, raw_html = page_text(url)
        verdict, why = judge(ev, text, raw_html)
    except Exception as e:
        return ev, "?", f"読めませんでした（{e}）"
    return ev, verdict, why


def main():
    all_events = load(EVENTS, {"events": []})["events"]
    today = now_jst().date().isoformat()
    events = [e for e in all_events if (e.get("end") or e["start"]) >= today]
    skipped = len(all_events) - len(events)
    with ThreadPoolExecutor(max_workers=6) as ex:
        res = list(ex.map(check, events))
    groups = {"NG": [], "NG~": [], "?": [], "OK~": [], "OK": []}
    for ev, v, why in res:
        groups[v].append((ev, why))
    lines = [f"# 年のチェック結果（{len(events)}件）",
             f"- 終わったイベントは対象外：{skipped}件",
             f"- 年が合わない疑い：{len(groups['NG'])}件",
             f"- 投稿日から見て年が合わない疑い（目安）：{len(groups['NG~'])}件",
             f"- 確認できなかった：{len(groups['?'])}件",
             f"- 投稿日から見て合っていた（目安）：{len(groups['OK~'])}件",
             f"- ページに年つきで書いてあり合っていた：{len(groups['OK'])}件", ""]
    for key, title in (("NG", "年が合わない疑い（先に見てください）"),
                       ("NG~", "投稿日から見て年が合わない疑い（目安・次に見てください）"),
                       ("?", "確認できなかったもの（目で見て確認）"),
                       ("OK~", "投稿日から見て合っていたもの（目安）"),
                       ("OK", "ページに年つきで書いてあり合っていたもの")):
        lines.append(f"## {title}")
        if not groups[key]:
            lines.append("なし")
        for ev, why in sorted(groups[key], key=lambda x: x[0]["start"]):
            lines.append(f"- {ev['start']} {ev['title']} — {why}\n  出典: {ev.get('source_url', '')}　id: `{ev['id']}`")
        lines.append("")
    out = "\n".join(lines)
    print(out)
    summ = os.environ.get("GITHUB_STEP_SUMMARY")
    if summ:
        with open(summ, "a", encoding="utf-8") as f:
            f.write(out + "\n")


if __name__ == "__main__":
    main()
