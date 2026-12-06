"""掲載済みイベント1件を、指示どおりに直して docs/events.json に反映する。
環境変数 EDIT_NAME（イベント名の一部）と EDIT_TEXT（直す内容）を受け取る。"""
import json, os, subprocess, sys
from common import *
import publish


def main():
    name = os.environ.get("EDIT_NAME", "").strip()
    text = os.environ.get("EDIT_TEXT", "").strip()
    if not name or not text:
        sys.exit("イベント名と直す内容の両方を入力してください")
    events = load(EVENTS, {"events": []})["events"]
    key = norm(name)
    hits = [e for e in events if key in norm(e["title"]) or name == e["id"]]
    if not hits:
        sys.exit(f"「{name}」に合うイベントが見つかりません")
    if len(hits) > 1:
        lines = "\n".join(f"  - {e['title']}（{e['id']}）" for e in hits)
        sys.exit(f"「{name}」に合うイベントが{len(hits)}件あります。もう少し詳しく入力してください:\n{lines}")
    ev = hits[0]
    before = json.dumps(ev, ensure_ascii=False, indent=2, sort_keys=True)
    save(ROOT / "work" / "event.json", ev)
    (ROOT / "work" / "comments.txt").write_text(text + "\n", encoding="utf-8")
    today = now_jst().strftime("%Y-%m-%d")
    prompt = (ROOT / "prompts" / "revise.md").read_text(encoding="utf-8").replace("{{TODAY}}", today)
    r = subprocess.run(["claude", "-p", prompt, "--model", "sonnet",
                        "--allowedTools", "WebFetch,Read,Write,Edit", "--max-turns", "30"])
    if r.returncode != 0:
        sys.exit("AIによる修正に失敗しました")
    new = load(ROOT / "work" / "event.json", None)
    if new is None or new.get("id") != ev["id"]:
        sys.exit("修正後のデータが正しくありません（idが変わっています）")
    after = json.dumps(new, ensure_ascii=False, indent=2, sort_keys=True)
    if before == after:
        sys.exit("変更がありませんでした。指示を書き直してみてください")
    print("=== 直した内容 ===")
    import difflib
    for l in difflib.unified_diff(before.splitlines(), after.splitlines(), "前", "後", lineterm=""):
        print(l)
    publish.main()


if __name__ == "__main__":
    main()
