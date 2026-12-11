"""承認されたイベント（work/event.json）を docs/events.json に反映する"""
import sys
from common import *
import news_card


def prune(events, today):
    """終わってから60日たったものを消す"""
    limit = (today - timedelta(days=60)).strftime("%Y-%m-%d")
    keep = []
    for e in events:
        last = e.get("end")
        if e.get("kind") == "opening" and e.get("open_date"):
            last = (datetime.strptime(e["open_date"], "%Y-%m-%d") + timedelta(days=45)).strftime("%Y-%m-%d")
        if (last or "9999") >= limit:
            keep.append(e)
    return keep


def main():
    ev = load(ROOT / "work" / "event.json", None)
    if ev is None:
        sys.exit("work/event.json が読めません")
    normalize(ev)
    errs = validate(ev)
    if errs:
        sys.exit("形式エラー: " + " / ".join(errs))
    now = now_jst()
    ev["approved_at"] = now.isoformat(timespec="seconds")
    ev.pop("needs_check", None)
    ev.pop("source_level", None)
    news_card.enrich(ev)
    data = load(EVENTS, {"events": []})
    for e in data["events"]:
        normalize(e)  # すでに載っているものも、時間の書き方を同じ形にそろえる
    events = [e for e in data["events"] if e["id"] != ev["id"]] + [ev]
    events = prune(events, now)
    events.sort(key=lambda e: (e.get("start", ""), e["id"]))
    save(EVENTS, {"updated_at": now.isoformat(timespec="seconds"), "events": events})
    print(f"掲載: {ev['title']}（全{len(events)}件）")


if __name__ == "__main__":
    main()
