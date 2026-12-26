"""管理ページの「＋追加」（編集部が指定したもの）を、候補のIssueにする。
  prepare … 渡されたURLのページと文章を work/add/ に置き、AIへの指示（work/add/prompt.md）を作る
  create  … AIが作った candidates/new.json をIssueにし、結果を GITHUB_OUTPUT の result に書く
結果：made（追加した）／ dup（もうある）／ ended（終わっている）／ none（日付などを読み取れない）"""
import os, re, sys
from common import *
import create_issues, prefetch

ADD = ROOT / "work" / "add"
CANDS = ROOT / "candidates" / "new.json"
SOURCE = "編集部の追加"


def rules():
    """巡回と同じルール（年の扱い〜1件の形）を prompts/collect.md からそのまま使う"""
    t = (ROOT / "prompts" / "collect.md").read_text(encoding="utf-8")
    i = t.index("## 年の扱い")
    return t[i:]


def prepare():
    url = os.environ.get("ADD_URL", "").strip()
    text = os.environ.get("ADD_TEXT", "").strip()
    if not url and not text:
        sys.exit("URLか文章のどちらかを入れてください")
    if url and not re.match(r"^https?://[^\s]+$", url):
        sys.exit("URLの形が正しくありません")
    ADD.mkdir(parents=True, exist_ok=True)
    (ADD / "url.txt").write_text(url + "\n", encoding="utf-8")
    (ADD / "text.txt").write_text(text + "\n", encoding="utf-8")
    page = ""
    if url:
        try:
            page = prefetch.to_text(prefetch.fetch(url), url)[:30000]
        except Exception as e:
            print(f"ページを読めませんでした: {e}")
    (ADD / "page.txt").write_text(page + "\n", encoding="utf-8")
    save(CANDS, [])
    head = (ROOT / "prompts" / "add.md").read_text(encoding="utf-8")
    p = (head + "\n" + rules()).replace("{{TODAY}}", now_jst().strftime("%Y-%m-%d"))
    (ADD / "prompt.md").write_text(p, encoding="utf-8")


def own_description():
    """文章に「説明文：〇〇」と書いてあれば、その言葉を取り出す（空行か文章の終わりまで）"""
    f = ADD / "text.txt"
    t = f.read_text(encoding="utf-8").replace("\r\n", "\n") if f.exists() else ""
    m = re.search(r"^[ \t　]*説明文[ \t　]*[：:]\s*(.+?)(?:\n[ \t　]*\n|\Z)", t, re.S | re.M)
    return "".join(l.strip() for l in m.group(1).splitlines()) if m else ""


def create():
    cands = load(CANDS, [])
    if isinstance(cands, dict):
        cands = [cands]
    if not isinstance(cands, list):
        cands = []
    cands = [c for c in cands if isinstance(c, dict)][:5]
    for ev in cands:
        ev["by_editor"] = True
        ev["source_name"] = SOURCE
        ev.pop("needs_check", None)
        ev["links"] = [l for l in ev.get("links") or [] if isinstance(l, dict) and str(l.get("url", "")).startswith("http")]
        if not str(ev.get("source_url") or "").startswith("http"):
            ev["source_url"] = ""
    own = own_description()
    if own and len(cands) == 1:
        cands[0]["description"] = own  # AIが書き直していても、編集長の言葉に戻す
    save(CANDS, cands)
    r = create_issues.main()
    result = next((k for k in ("made", "dup", "ended") if r[k]), "none")
    print("結果:", result, r)
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"result={result}\n")


if __name__ == "__main__":
    {"prepare": prepare, "create": create}[sys.argv[1]]()
