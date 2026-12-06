"""たまった「完了で閉じたけど未掲載」の候補のうち、重複と終了済みを「実施しない」に直す。
載せていいものは触らない（次の承認で sweep.py が載せる）。
DRY_RUN=true（既定）のときは、何を直すかを表示するだけで何も変えない。"""
import json, os, subprocess
from common import *
from create_issues import similar

REPO = os.environ["GITHUB_REPOSITORY"]
LABEL = "掲載済"
DRY = os.environ.get("DRY_RUN", "true") != "false"


def gh(*args, check=True):
    return subprocess.run(["gh", *args], capture_output=True, text=True, check=check).stdout


def brief(e):
    return {"title": e["title"], "start": e["start"], "end": e.get("end") or e["start"]}


def main():
    today = now_jst().strftime("%Y-%m-%d")
    published = load(EVENTS, {"events": []})["events"]
    pub_ids = {e["id"] for e in published}
    kept = [brief(e) for e in published]
    issues = json.loads(gh("issue", "list", "-R", REPO, "--state", "closed", "--label", "候補",
                           "--limit", "1000", "--json", "number,title,body,stateReason,labels"))
    issues.sort(key=lambda i: i["number"])
    parsed = []
    for i in issues:
        try:
            ev = extract_json(i["body"] or "")
        except Exception:
            continue
        parsed.append((i, ev))
    # 先に「実施しない」にしたものを、重複判定の基準に入れる
    for i, ev in parsed:
        if i["stateReason"] == "NOT_PLANNED" and ev.get("start"):
            kept.append(brief(ev))
    fix = []
    for i, ev in parsed:
        done = LABEL in [l["name"] for l in i["labels"]]
        if i["stateReason"] != "COMPLETED" or done or ev.get("id") in pub_ids:
            continue
        reason = None
        if ev.get("end", "9999") < today:
            reason = "終了済み"
        elif any(similar(ev, o) for o in kept):
            reason = "重複"
        if reason:
            fix.append((i["number"], i["title"], reason))
        else:
            kept.append(brief(ev))
    print(f"{'【試走】' if DRY else ''}「実施しない」に直す: {len(fix)}件")
    for n, t, r in fix:
        print(f"  #{n} {t}（{r}）")
        if not DRY:
            gh("api", "-X", "PATCH", f"repos/{REPO}/issues/{n}", "-f", "state=closed",
               "-f", "state_reason=not_planned")
            gh("issue", "comment", str(n), "-R", REPO, "--body", f"自動整理：{r}のため「実施しない」に変更しました。", check=False)


if __name__ == "__main__":
    main()
