"""candidates/new.json の候補を1件ずつGitHub Issueにする"""
import json, subprocess, sys
from common import *

LABEL = "候補"


def gh(*args, input=None):
    return subprocess.run(["gh", *args], input=input, text=True, capture_output=True, check=True).stdout


def issue_body(ev):
    cats = " / ".join(CAT_NAMES.get(c, c) for c in ev.get("categories", []))
    links = "\n".join(f"- [{l['label']}]({l['url']})" for l in ev.get("links", []))
    warn = "\n> ⚠️ 公式ページで確認できていません。出典を見てから判断してください。\n" if ev.get("needs_check") else ""
    details = f"\n**補足**　{ev['details']}\n" if ev.get("details") else ""
    return f"""{warn}
**日付**　{ev['date_label'].replace(chr(10), ' ')}
**時間・会場・料金**　{ev['meta']}
**カテゴリ**　{cats}

{ev['description']}
{details}
{links}

出典：[{ev.get('source_name', '')}]({ev['source_url']})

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


def main():
    cands = load(ROOT / "candidates" / "new.json", [])
    if not isinstance(cands, list) or not cands:
        print("新しい候補なし")
        return
    known = load(KNOWN, {"ids": [], "urls": [], "keys": []})
    published = load(EVENTS, {"events": []})["events"]
    ids = set(known["ids"]) | {e["id"] for e in published}
    urls = set(known["urls"])
    keys = set(known["keys"]) | {norm(e["title"]) + e["start"] for e in published}
    seen = [{"title": e["title"], "start": e["start"], "end": e["end"]} for e in published] + known.get("events", [])

    subprocess.run(["gh", "label", "create", LABEL, "--color", "1769c2", "--force"], capture_output=True)
    made = 0
    for ev in cands:
        errs = validate(ev)
        if errs:
            print("スキップ（形式エラー）:", ev.get("title"), errs)
            continue
        key = norm(ev["title"]) + ev["start"]
        if ev["id"] in ids or key in keys or any(similar(ev, o) for o in seen):
            print("スキップ（既出）:", ev["title"])
            continue
        title = f"{ev['date_label']}｜{ev['title']}".replace("\n", " ")
        gh("issue", "create", "--title", title[:200], "--label", LABEL, "--body-file", "-", input=issue_body(ev))
        ids.add(ev["id"]); keys.add(key); urls.add(ev["source_url"])
        seen.append({"title": ev["title"], "start": ev["start"], "end": ev["end"]})
        made += 1
        print("Issue作成:", title)
    events_log = [o for o in seen if o not in [{"title": e["title"], "start": e["start"], "end": e["end"]} for e in published]]
    save(KNOWN, {"ids": sorted(ids), "urls": sorted(urls), "keys": sorted(keys), "events": events_log[-500:]})
    print(f"{made}件のIssueを作成")


if __name__ == "__main__":
    main()
