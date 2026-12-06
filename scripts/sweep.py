"""閉じて「完了」にした候補Issueのうち、まだ載せていないものを全部 docs/events.json に反映する。
続けて何件閉じても、最後の1回の実行がまとめて拾うので、取りこぼさない。
載せたIssueには「掲載済み」ラベルを付ける。"""
import json, os, subprocess, sys
from common import *
import publish

REPO = os.environ["GITHUB_REPOSITORY"]
LABEL = "掲載済み"


def gh(*args, check=True):
    return subprocess.run(["gh", *args], capture_output=True, text=True, check=check).stdout


def comment(n, msg):
    gh("issue", "comment", str(n), "-R", REPO, "--body", msg, check=False)


def main():
    gh("label", "create", LABEL, "-R", REPO, "--color", "0e8a16", "--force", check=False)
    issues = json.loads(gh("issue", "list", "-R", REPO, "--state", "closed", "--label", "候補",
                           "--limit", "300", "--json", "number,title,body,stateReason,labels"))
    todo = [i for i in issues
            if i.get("stateReason") == "COMPLETED"
            and LABEL not in [l["name"] for l in i["labels"]]]
    todo.sort(key=lambda i: i["number"])
    print(f"未掲載の承認済み: {len(todo)}件")
    published = {e["id"] for e in load(EVENTS, {"events": []})["events"]}
    failed = 0
    for i in todo:
        n, title = i["number"], i["title"]
        try:
            ev = extract_json(i["body"] or "")
        except Exception as e:
            print(f"NG #{n} {title}: {e}", file=sys.stderr)
            comment(n, f"⚠️ 掲載に失敗しました（Issue本文からデータを取り出せません）: {e}")
            failed += 1
            continue
        if ev.get("id") in published:
            gh("issue", "edit", str(n), "-R", REPO, "--add-label", LABEL, check=False)
            print(f"済 #{n} {title}（すでに掲載済み）")
            continue
        save(ROOT / "work" / "event.json", ev)
        cm = gh("api", f"repos/{REPO}/issues/{n}/comments", "--jq",
                '[.[] | select(.user.type != "Bot") | .body] | join("\\n---\\n")', check=False).strip()
        if cm:
            (ROOT / "work" / "comments.txt").write_text(cm + "\n", encoding="utf-8")
            today = now_jst().strftime("%Y-%m-%d")
            prompt = (ROOT / "prompts" / "revise.md").read_text(encoding="utf-8").replace("{{TODAY}}", today)
            r = subprocess.run(["claude", "-p", prompt, "--model", "sonnet",
                                "--allowedTools", "WebFetch,Read,Write,Edit", "--max-turns", "30"])
            if r.returncode != 0:
                print(f"NG #{n} {title}: コメント反映に失敗", file=sys.stderr)
                comment(n, "⚠️ コメントの指示を反映できませんでした。Actionsのログを確認してください。")
                failed += 1
                continue
        try:
            publish.main()
        except SystemExit as e:
            print(f"NG #{n} {title}: {e}", file=sys.stderr)
            comment(n, f"⚠️ 掲載に失敗しました: {e}")
            failed += 1
            continue
        gh("issue", "edit", str(n), "-R", REPO, "--add-label", LABEL, check=False)
        comment(n, "掲載しました。5分ほどでページに反映されます。")
        published.add(ev.get("id"))
    if failed:
        sys.exit(f"{failed}件失敗")


if __name__ == "__main__":
    main()
