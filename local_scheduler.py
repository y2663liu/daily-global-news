"""Run a daily job while this process stays open."""

import os
from pathlib import Path
import subprocess
import sys
import time

from dotenv import load_dotenv
import schedule

ROOT = Path(__file__).resolve().parent
SCRIPT = ROOT / "daily_global_news.py"


def job():
    result = subprocess.run([sys.executable, str(SCRIPT)], cwd=ROOT)
    if result.returncode:
        print("日报运行失败，请查看 logs/run.log。", file=sys.stderr)


def main():
    load_dotenv(ROOT / ".env", interpolate=False)
    when = os.getenv("RUN_AT", "").strip() or "08:30"
    schedule.every().day.at(when).do(job)
    print(f"每天本地时间 {when} 运行。按 Ctrl+C 退出。")
    try:
        while True:
            schedule.run_pending()
            time.sleep(15)
    except KeyboardInterrupt:
        return


if __name__ == "__main__":
    main()
