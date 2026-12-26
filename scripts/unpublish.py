"""掲載中のイベントを docs/events.json から取り下げる（環境変数 UNPUBLISH_ID = イベントのid。カンマ区切りで複数可）。
取り下げたイベントは data/withdrawn.json に残す（管理ページの「取り下げ済み」から戻せる）。
元の候補Issueは閉じたまま残るので、巡回で同じ候補がもう一度出ることはない。"""
import os, sys
from common import *
from publish import prune

WITHDRAWN = ROOT / "data" / "withdrawn.json"


def unpublish(target):
    data = load(EVENTS, {"events": []})
    hit = [e for e in data["events"] if e["id"] == target]
    if len(hit) != 1:
        print(f"idが一致するイベントが{len(hit)}件です: {target}", file=sys.stderr)
        return False
    now = now_jst()
    events = [e for e in data["events"] if e["id"] != target]
    save(EVENTS, {"updated_at": now.isoformat(timespec="seconds"), "events": events})

    gone = dict(hit[0])
    gone["withdrawn_at"] = now.isoformat(timespec="seconds")
    wd = [e for e in load(WITHDRAWN, {"events": []})["events"] if e["id"] != target] + [gone]
    wd = prune(wd, now)  # 終わって60日たったものは、取り下げ済みからも消す
    save(WITHDRAWN, {"events": wd})
    print(f"取り下げ: {hit[0]['title']}（掲載中{len(events)}件・取り下げ済み{len(wd)}件）")
    return True


targets = [t.strip() for t in os.environ.get("UNPUBLISH_ID", "").split(",") if t.strip()]
if not targets:
    sys.exit("UNPUBLISH_ID が空です")
if not any([unpublish(t) for t in targets]):
    sys.exit("取り下げたものはありません")
