"""イベントのリンクに旭川経済新聞の記事があれば、記事のタイトルとサムネールを読み取って news_card に入れる。
読み取れなかったときは何も入れない（ページ側は太字リンクだけを出す）。"""
import html, re, urllib.request

NEWS_RE = re.compile(r"^https://asahikawa\.keizai\.biz/[^\s]+")
IMG_RE = re.compile(r"^https://images\.keizai\.biz/[^\s\"'<>]+")


def _meta(page, prop):
    for pat in (r'<meta[^>]+property=["\']%s["\'][^>]+content=["\']([^"\']*)["\']' % prop,
                r'<meta[^>]+content=["\']([^"\']*)["\'][^>]+property=["\']%s["\']' % prop):
        m = re.search(pat, page, re.I)
        if m:
            return html.unescape(m.group(1)).strip()
    return ""


def parse(page):
    title = re.sub(r"\s*[-－|｜]\s*旭川経済新聞\s*$", "", _meta(page, "og:title"))
    image = _meta(page, "og:image")
    if title and IMG_RE.match(image):
        return {"title": title, "image": image}
    return None


def news_url(ev):
    for l in ev.get("links") or []:
        if NEWS_RE.match(str(l.get("url", ""))):
            return l["url"]
    return None


def enrich(ev):
    url = news_url(ev)
    if not url:
        ev.pop("news_card", None)
        return
    old = ev.get("news_card") or {}
    if old.get("url") == url and old.get("title") and old.get("image"):
        return
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (asahikawa-event-guide)"})
        page = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "replace")
        card = parse(page)
    except Exception as e:
        print(f"記事カード: 読み取れませんでした（{url}）: {e}")
        return
    if card:
        card["url"] = url
        ev["news_card"] = card
        print(f"記事カード: {card['title']}")
    else:
        print(f"記事カード: タイトル・画像が見つかりませんでした（{url}）")
