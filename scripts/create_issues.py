"""candidates/new.json の候補を1件ずつGitHub Issueにする"""
import json, subprocess, sys
from urllib.parse import quote
from common import *

LABEL = "候補"


def gh(*args, input=None):
    return subprocess.run(["gh", *args], input=input, text=True, capture_output=True, check=True).stdout


def search_url(q):
    return "https://www.google.com/search?q=" + quote(q)


def source_banner(ev):
    """Issueの一番上に出す、出典の確かさの1行（載せたページには出ない）"""
    if ev.get("by_editor"):
        return "✏️ 編集部の追加\n"
    lv = ev.get("source_level")
    if lv == "official":
        return "✅ 出典：公式サイト\n"
    if lv == "sns":
        return "✅ 出典：公式SNS\n"
    if lv == "local_site" or ev.get("needs_check"):
        name = ev.get("source_name") or "ローカル情報サイト"
        t = ev.get("title", "")
        return (f"> ⚠️ 公式は見つかりませんでした。出典は「{name}」の記事です。載せるなら、記事を見て確かめてから「完了」で閉じてください。\n>\n"
                f"> 探す：[公式SNS]({search_url(t + ' 旭川 Instagram')}) ／ [公式サイト]({search_url(t + ' 旭川 公式')})\n>\n"
                "> 見つけたら、コメントにURLを書いてから「完了」で閉じると、リンクに入ります。\n")
    return ""


def issue_body(ev):
    cats = " / ".join(CAT_NAMES.get(c, c) for c in ev.get("categories", []))
    links = "\n".join(f"- [{l['label']}]({l['url']})" for l in ev.get("links", []))
    banner = source_banner(ev)
    warn = f"\n{banner}\n" if banner else ""
    details = f"\n**補足**　{ev['details']}\n" if ev.get("details") else ""
    return f"""{warn}
**日付**　{ev['date_label'].replace(chr(10), ' ')}
**時間・会場・料金**　{ev['meta']}
**カテゴリ**　{cats}

{ev['description']}
{details}
{links}

出典：{f"[{ev.get('source_name', '')}]({ev['source_url']})" if ev.get('source_url') else ev.get('source_name', '')}

---
✅ 載せる → 「Close as completed（完了として閉じる）」
❌ 載せない → 「Close as not planned（対応しないで閉じる）」
✏️ 直してから載せる → コメントで指示を書いてから「完了として閉じる」

{MARK_START}
```json
{json.dumps(ev, ensure_ascii=False, indent=2)}
```
{MARK_END}
"""


def bigrams(s):
    return {s[i:i + 2] for i in range(len(s) - 1)} or {s}


def similar(a, b):
    """開始日・終了日が同じで、名前がほぼ同じなら同じイベントとみなす"""
    if a["start"] != b["start"] or a["end"] != b["end"]:
        return False
    x, y = norm(a["title"]), norm(b["title"])
    if not x or not y:
        return False
    if x in y or y in x:
        return True
    bx, by = bigrams(x), bigrams(y)
    return len(bx & by) / len(bx | by) >= 0.6


def existing_issue_events():
    """GitHub上の候補Issueを、開いている・閉じた（完了/実施しない）を問わず全部読み、
    data/known.json が空でも二重に作らないようにする。"""
    try:
        out = gh("issue", "list", "--state", "all", "--label", LABEL, "--limit", "1000", "--json", "body")
        rows = json.loads(out)
    except Exception as e:
        print("既存Issueの取得に失敗（known.jsonだけで判定します）:", e)
        return []
    evs = []
    for r in rows:
        try:
            evs.append(extract_json(r.get("body") or ""))
        except Exception:
            pass
    return evs


def main():
    cands = load(ROOT / "candidates" / "new.json", [])
    if not isinstance(cands, list) or not cands:
        print("新しい候補なし")
        return {"made": 0, "error": 0, "ended": 0, "dup": 0}
    known = load(KNOWN, {"ids": [], "urls": [], "keys": []})
    published = load(EVENTS, {"events": []})["events"]
    ids = set(known["ids"]) | {e["id"] for e in published}
    urls = set(known["urls"])
    keys = set(known["keys"]) | {norm(e["title"]) + e["start"] for e in published}
    seen = [{"title": e["title"], "start": e["start"], "end": e["end"]} for e in published] + known.get("events", [])
    for e in existing_issue_events():
        ids.add(e.get("id"))
        if e.get("title") and e.get("start"):
            keys.add(norm(e["title"]) + e["start"])
            seen.append({"title": e["title"], "start": e["start"], "end": e.get("end") or e["start"]})
    today = now_jst().strftime("%Y-%m-%d")

    subprocess.run(["gh", "label", "create", LABEL, "--color", "1769c2", "--force"], capture_output=True)
    made = 0
    count = {"error": 0, "ended": 0, "dup": 0}
    for ev in cands:
        normalize(ev)
        errs = validate(ev)
        if errs:
            print("スキップ（形式エラー）:", ev.get("title"), errs)
            count["error"] += 1
            continue
        if ev["end"] < today:
            print("スキップ（終了済み）:", ev["title"])
            count["ended"] += 1
            continue
        key = norm(ev["title"]) + ev["start"]
        if ev["id"] in ids or key in keys or any(similar(ev, o) for o in seen):
            print("スキップ（既出）:", ev["title"])
            count["dup"] += 1
            continue
        title = f"{ev['date_label']}｜{ev['title']}".replace("\n", " ")
        gh("issue", "create", "--title", title[:200], "--label", LABEL, "--body-file", "-", input=issue_body(ev))
        ids.add(ev["id"]); keys.add(key)
        if ev.get("source_url"):
            urls.add(ev["source_url"])
        seen.append({"title": ev["title"], "start": ev["start"], "end": ev["end"]})
        made += 1
        print("Issue作成:", title)
    events_log = [o for o in seen if o not in [{"title": e["title"], "start": e["start"], "end": e["end"]} for e in published]]
    save(KNOWN, {"ids": sorted(ids), "urls": sorted(urls), "keys": sorted(keys), "events": events_log[-500:]})
    print(f"{made}件のIssueを作成")
    return {"made": made, **count}


if __name__ == "__main__":
    main()
