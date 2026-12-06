"""取り下げ済み（data/withdrawn.json）のイベントを、掲載中（docs/events.json）に戻す。
環境変数 RESTORE_ID = イベントのid"""
import os, sys
from common import *
from publish import prune

WITHDRAWN = ROOT / "data" / "withdrawn.json"

target = os.environ.get("RESTORE_ID", "").strip()
if not target:
    sys.exit("RESTORE_ID が空です")
wd = load(WITHDRAWN, {"events": []})["events"]
hit = [e for e in wd if e["id"] == target]
if len(hit) != 1:
    sys.exit(f"取り下げ済みに、idが一致するイベントが{len(hit)}件です: {target}")
ev = dict(hit[0])
ev.pop("withdrawn_at", None)
now = now_jst()
if not prune([ev], now):
    sys.exit("終わってから60日以上たっているので、戻せません")
data = load(EVENTS, {"events": []})
events = [e for e in data["events"] if e["id"] != target] + [ev]
events.sort(key=lambda e: (e.get("start", ""), e["id"]))
save(EVENTS, {"updated_at": now.isoformat(timespec="seconds"), "events": events})
save(WITHDRAWN, {"events": [e for e in wd if e["id"] != target]})
print(f"戻しました: {ev['title']}（掲載中{len(events)}件）")
