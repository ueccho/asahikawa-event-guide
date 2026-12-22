"""巡回（収集）の動きを調べる。入力は `gh run list --json createdAt` の結果（標準入力）。
  guard    … 今日（日本時間）すでに成功した巡回があれば「skip=true」を出す（予備の予約が二重に動かないため）
  watchdog … 最後に成功した巡回から30時間以上たっていれば、失敗で終わる（GitHubの失敗メールで気づける）"""
import datetime as dt, json, os, sys

JST = dt.timezone(dt.timedelta(hours=9))
STALE_HOURS = 30


def parse(runs):
    return sorted(dt.datetime.fromisoformat(r["createdAt"].replace("Z", "+00:00")) for r in runs)


def skip_today(runs, now):
    start = now.astimezone(JST).replace(hour=0, minute=0, second=0, microsecond=0)
    return any(t >= start for t in parse(runs))


def stale_hours(runs, now):
    ts = parse(runs)
    return None if not ts else (now - ts[-1]).total_seconds() / 3600


def out(line):
    print(line)
    f = os.environ.get("GITHUB_OUTPUT")
    if f:
        with open(f, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")


def main():
    mode = sys.argv[1]
    runs = json.load(sys.stdin)
    now = dt.datetime.now(dt.timezone.utc)
    if mode == "guard":
        out("skip=" + ("true" if skip_today(runs, now) else "false"))
    else:
        h = stale_hours(runs, now)
        if h is None or h >= STALE_HOURS:
            msg = "成功した巡回の記録がありません" if h is None else f"最後に成功した巡回から {h:.0f} 時間たっています"
            print("巡回が止まっています。" + msg)
            sys.exit(1)
        print(f"巡回は動いています（最後の成功から {h:.1f} 時間）")


if __name__ == "__main__":
    main()
