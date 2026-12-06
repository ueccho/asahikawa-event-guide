"""掲載中のイベントを docs/events.json から取り下げる（環境変数 UNPUBLISH_ID = イベントのid）。
元の候補Issueは閉じたまま残るので、巡回で同じ候補がもう一度出ることはない。"""
import os, sys
from common import *

target = os.environ.get("UNPUBLISH_ID", "").strip()
if not target:
    sys.exit("UNPUBLISH_ID が空です")
data = load(EVENTS, {"events": []})
hit = [e for e in data["events"] if e["id"] == target]
if len(hit) != 1:
    sys.exit(f"idが一致するイベントが{len(hit)}件です: {target}")
events = [e for e in data["events"] if e["id"] != target]
save(EVENTS, {"updated_at": now_jst().isoformat(timespec="seconds"), "events": events})
print(f"取り下げ: {hit[0]['title']}（残り{len(events)}件）")
