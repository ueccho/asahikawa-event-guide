"""sources.yml のページを丸ごとダウンロードして、AIが読みやすいテキストにして work/pages/ に保存する。
リンクは「文字 <URL>」の形で残すので、AIは詳細ページをたどれる。"""
import re, sys, urllib.request
from html.parser import HTMLParser
from urllib.parse import urljoin
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "work" / "pages"
SKIP_TAGS = {"script", "style", "noscript", "svg", "head"}
BLOCK = {"p", "div", "li", "tr", "br", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "dt", "dd", "table", "ul", "ol"}


class Text(HTMLParser):
    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base, self.out, self.skip, self.href = base, [], 0, None

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS:
            self.skip += 1
        elif tag == "a":
            self.href = dict(attrs).get("href")
        elif tag in BLOCK:
            self.out.append("\n")
        elif tag in ("td", "th"):
            self.out.append(" | ")

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS and self.skip:
            self.skip -= 1
        elif tag == "a" and self.href:
            h = self.href
            if not h.startswith(("javascript:", "#", "mailto:", "tel:")):
                self.out.append(f" <{urljoin(self.base, h)}>")
            self.href = None
        elif tag in BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)

    def text(self):
        t = "".join(self.out)
        t = re.sub(r"[ \t　]+", " ", t)
        t = re.sub(r"\n\s*\n+", "\n", t)
        return t.strip()


def read_sources():
    items, cur = [], {}
    for line in (ROOT / "sources.yml").read_text(encoding="utf-8").splitlines():
        m = re.match(r"\s*-\s*name:\s*(.+)", line)
        if m:
            if cur: items.append(cur)
            cur = {"name": m.group(1).strip()}
            continue
        m = re.match(r"\s+(type|url):\s*\"?([^\"#]*)\"?", line)
        if m and cur:
            cur[m.group(1)] = m.group(2).strip()
    if cur: items.append(cur)
    return items


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (asahikawa-event-guide)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
        cs = r.headers.get_content_charset()
    for enc in [cs, "utf-8", "cp932", "euc-jp"]:
        if not enc: continue
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            pass
    return raw.decode("utf-8", "replace")


def to_text(html, base):
    p = Text(base)
    p.feed(html)
    return p.text()


def expand(url):
    """{NEXT_YYYYMM} を翌月（日本時間）に置きかえる"""
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone(timedelta(hours=9)))
    y, m = (now.year + 1, 1) if now.month == 12 else (now.year, now.month + 1)
    return url.replace("{NEXT_YYYYMM}", f"{y}{m:02d}")


def main():
    import json
    from datetime import datetime, timedelta, timezone
    OUT.mkdir(parents=True, exist_ok=True)
    checked = datetime.now(timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M")
    status = []
    for i, s in enumerate(read_sources(), 1):
        url = expand(s.get("url", ""))
        if s.get("type") not in ("official", "aggregator") or not url.startswith("http"):
            continue
        row = {"no": i, "name": s["name"], "url": url}
        try:
            text = to_text(fetch(url), url)
            (OUT / f"{i:02d}.txt").write_text(f"観測先: {s['name']}\nURL: {url}\n\n{text}\n", encoding="utf-8")
            print(f"OK  {s['name']}（{len(text)}文字）")
            row.update(ok=True, chars=len(text))
        except Exception as e:
            print(f"NG  {s['name']}: {e}", file=sys.stderr)
            row.update(ok=False, chars=0, error=str(e)[:120])
        status.append(row)
    (ROOT / "data").mkdir(exist_ok=True)
    (ROOT / "data" / "status.json").write_text(
        json.dumps({"checked": checked, "sources": status}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
