"""前回までに読んだ行を省いて、新しく出た行だけを work/pages/ に残す（AIの使用量を減らすため）。
- 前回の行は data/seen/NN.txt に記録してある。初回やファイルが無いときは全文を残す。
- 新しい行の直前2行は文脈として残す（見出しだけ同じで日付が変わった場合に備える）。
- data/seen/ の更新は、候補作りが成功したあとに `--save` で行う（失敗したときは更新しない）。"""
import sys, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGES = ROOT / "work" / "pages"
FULL = ROOT / "work" / "pages_full"
SEEN = ROOT / "data" / "seen"
CONTEXT = 2


def body_lines(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    return lines[:3], [l for l in lines[3:]]


def diff():
    FULL.mkdir(parents=True, exist_ok=True)
    for p in sorted(PAGES.glob("*.txt")):
        shutil.copy(p, FULL / p.name)
        head, lines = body_lines(p)
        seen_file = SEEN / p.name
        if not seen_file.exists():
            print(f"全文  {p.name}（初回・{len(lines)}行）")
            continue
        seen = set(seen_file.read_text(encoding="utf-8").splitlines())
        keep = set()
        for i, l in enumerate(lines):
            if l.strip() and l not in seen:
                for j in range(max(0, i - CONTEXT), i + 1):
                    keep.add(j)
        out = [lines[i] for i in sorted(keep)]
        new_n = sum(1 for l in lines if l.strip() and l not in seen)
        note = "（前回までに読んだ行は省いてあります。ここにあるのは新しく出た行と、その直前の行だけです）"
        if not out:
            out = ["（前回から変わった部分はありません）"]
        p.write_text("\n".join(head[:2] + [note, ""] + out) + "\n", encoding="utf-8")
        print(f"差分  {p.name}（全{len(lines)}行 → 新規{new_n}行）")


def save():
    SEEN.mkdir(parents=True, exist_ok=True)
    for p in sorted(FULL.glob("*.txt")):
        _, lines = body_lines(p)
        (SEEN / p.name).write_text("\n".join(l for l in lines if l.strip()) + "\n", encoding="utf-8")
    print("data/seen を更新しました")


if __name__ == "__main__":
    save() if "--save" in sys.argv else diff()
