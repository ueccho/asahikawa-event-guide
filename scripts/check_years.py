"""掲載中のイベントについて、出典ページに書いてある日付の年と、登録してある年が合っているかを調べる。
AIは使わない。結果は画面（Actionsの実行結果の要約）に出すだけで、データは変更しない。"""
import html, os, re, sys, unicodedata, urllib.request
from concurrent.futures import ThreadPoolExecutor
from common import *

UA = "Mozilla/5.0 (compatible; asahikawa-event-guide-check/1.0)"
FULL = re.compile(r"(?<!\d)(20\d{2})\s*[年/.\-]\s*(\d{1,2})\s*[月/.\-]\s*(\d{1,2})(?!\d)")
REIWA = re.compile(r"令和\s*(\d{1,2})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日")


def page_text(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ja"})
    with urllib.request.urlopen(req, timeout=25) as r:
        ctype = r.headers.get("Content-Type", "")
        raw = r.read(3_000_000)
    if "pdf" in ctype.lower() or raw[:4] == b"%PDF":
        raise ValueError("PDF（手で確認してください）")
    m = re.search(r"charset=([\w\-]+)", ctype, re.I) or re.search(rb"charset=[\"']?([\w\-]+)", raw[:3000], re.I)
    enc = (m.group(1).decode() if isinstance(m.group(1), bytes) else m.group(1)) if m else "utf-8"
    try:
        t = raw.decode(enc, errors="replace")
    except LookupError:
        t = raw.decode("utf-8", errors="replace")
    t = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", " ", t)
    t = re.sub(r"(?s)<[^>]+>", " ", t)
    return unicodedata.normalize("NFKC", html.unescape(t))


def dates_with_year(text):
    out = {(int(y), int(m), int(d)) for y, m, d in FULL.findall(text)}
    out |= {(2018 + int(n), int(m), int(d)) for n, m, d in REIWA.findall(text)}
    return out


def judge(ev, text):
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
    return "?", "ページに、年つきで同じ月日の記載が見つからない（年の確認はできませんでした）"


def check(ev):
    url = ev.get("source_url") or ""
    if not url.startswith("http"):
        return ev, "?", "出典URLがありません"
    try:
        verdict, why = judge(ev, page_text(url))
    except Exception as e:
        return ev, "?", f"読めませんでした（{e}）"
    return ev, verdict, why


def main():
    events = load(EVENTS, {"events": []})["events"]
    with ThreadPoolExecutor(max_workers=6) as ex:
        res = list(ex.map(check, events))
    groups = {"NG": [], "?": [], "OK": []}
    for ev, v, why in res:
        groups[v].append((ev, why))
    lines = [f"# 年のチェック結果（{len(events)}件）",
             f"- 年が合わない疑い：{len(groups['NG'])}件",
             f"- 確認できなかった：{len(groups['?'])}件",
             f"- 合っていた：{len(groups['OK'])}件", ""]
    for key, title in (("NG", "年が合わない疑い（先に見てください）"), ("?", "確認できなかったもの（目で見て確認）"), ("OK", "合っていたもの")):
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
