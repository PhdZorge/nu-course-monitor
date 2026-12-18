#!/usr/bin/env python3
"""Monitor seat availability for NU courses via the public registrar catalog API.

Sends a notification when a watched section gets free seats, becomes full,
or changes capacity. Notifications: Telegram (TG_TOKEN + TG_CHAT_ID) and/or
ntfy.sh (NTFY_TOPIC). Without any of them, prints to stdout only.
"""
import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://registrar.nu.edu.kz/my-registrar/public-course-catalog/json"
TERM_ID = os.environ.get("TERM_ID", "826")  # 826 = Spring 2027

# (course id in registrar, display name, section)
WATCH = [
    ("2280", "ECON 211", "1L"),
    ("207", "ECON 202", "1L"),
    ("4672", "KOR 101", "1L"),
    ("4881", "WCS 210/ASC 200", "4L"),
    ("145", "BIOL 101", "2L"),
]

STATE_FILE = Path(os.environ.get("STATE_FILE", Path(__file__).with_name("state.json")))


def post(data: dict) -> object:
    body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(API, data=body, headers={"User-Agent": "course-monitor/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def notify(text: str) -> None:
    print(text)
    tg_token, tg_chat = os.environ.get("TG_TOKEN"), os.environ.get("TG_CHAT_ID")
    if tg_token and tg_chat:
        try:
            data = urllib.parse.urlencode({"chat_id": tg_chat, "text": text}).encode()
            urllib.request.urlopen(f"https://api.telegram.org/bot{tg_token}/sendMessage", data, timeout=30)
        except Exception as e:
            print(f"telegram error: {e}", file=sys.stderr)
    topic = os.environ.get("NTFY_TOPIC")
    if topic:
        try:
            req = urllib.request.Request(f"https://ntfy.sh/{topic}", data=text.encode(),
                                         headers={"Title": "NU registrar", "Priority": "high"})
            urllib.request.urlopen(req, timeout=30)
        except Exception as e:
            print(f"ntfy error: {e}", file=sys.stderr)


def main() -> int:
    old = json.loads(STATE_FILE.read_text()) if STATE_FILE.exists() else {}
    new, msgs, errors = {}, [], []

    for course_id, name, section in WATCH:
        key = f"{name} {section}"
        try:
            rows = post({"method": "getSchedule", "courseId": course_id, "termId": TERM_ID})
        except Exception as e:
            errors.append(f"{key}: {e}")
            if key in old:
                new[key] = old[key]
            continue
        row = next((r for r in rows if r.get("ST") == section), None)
        if row is None:
            new[key] = None
            if old.get(key) is not None:
                msgs.append(f"⚠️ {key}: секция пропала из расписания")
            continue
        enr, cap = int(row["ENR"]), int(row["CAPACITY"])
        free = cap - enr
        new[key] = {"enr": enr, "cap": cap}
        prev = old.get(key)
        line = f"{key}: {enr}/{cap}, свободно {max(free, 0)} ({row['DAYS'].strip()} {row['TIMES']})"
        if prev is None:
            if key not in old:  # first run
                msgs.append(f"👀 Слежу: {line}")
            elif free > 0:
                msgs.append(f"🆕 Секция появилась: {line}")
            continue
        prev_free = prev["cap"] - prev["enr"]
        if free > 0 and prev_free <= 0:
            msgs.append(f"✅ МЕСТО ОСВОБОДИЛОСЬ! {line}")
        elif free <= 0 < prev_free:
            msgs.append(f"⛔ Заполнено: {line}")
        elif cap != prev["cap"]:
            msgs.append(f"ℹ️ Изменилась вместимость {prev['cap']}→{cap}: {line}")

    # alert on errors only if they persist (not just one flaky request)
    err_count = old.get("_errors", 0) + 1 if errors else 0
    new["_errors"] = err_count
    if err_count == 3:
        msgs.append("❗ Монитор не может достучаться до registrar:\n" + "\n".join(errors))

    if msgs:
        notify("\n".join(msgs))
    STATE_FILE.write_text(json.dumps(new, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
