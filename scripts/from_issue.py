"""Issue本文からイベントデータを取り出して work/event.json に保存"""
import os, sys
from common import *

try:
    ev = extract_json(os.environ.get("ISSUE_BODY", ""))
except Exception as e:
    sys.exit(str(e))
save(ROOT / "work" / "event.json", ev)
print("取り出し:", ev.get("title"))
