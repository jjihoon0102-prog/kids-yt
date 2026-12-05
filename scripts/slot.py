#!/usr/bin/env python3
"""Pick the upload slot a run should produce an episode for.

Usage:
  python3 scripts/slot.py --settings settings.json --episodes episodes.json [--mode daily|watchdog|manual] [--now ISO]

settings.json : the dashboard's settings/main document (weekdaySlot, weekendSlot as "HH:MM", US Eastern time)
episodes.json : a JSON list of episode documents (at least date, status; startedAt in ms for status "producing")

Rules (see docs/PIPELINE.md):
- One slot per US-Eastern calendar day: weekdaySlot Mon-Fri, weekendSlot Sat-Sun.
- A slot is open when it is at least LEAD_MIN minutes away and no episode for that date
  is scheduled or published, and none is producing (started under STALE_MIN minutes ago).
- watchdog looks at today and tomorrow, daily up to 2 days ahead, manual up to 3.
- The earliest open slot wins. Prints one JSON object.
"""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
KST = ZoneInfo("Asia/Seoul")
LEAD_MIN = 75
STALE_MIN = 120


def slot_for(day, settings):
    weekend = day.weekday() >= 5
    hhmm = (settings.get("weekendSlot") if weekend else settings.get("weekdaySlot")) or ("08:00" if weekend else "15:00")
    hh, mm = (int(x) for x in hhmm.split(":"))
    return datetime(day.year, day.month, day.day, hh, mm, tzinfo=ET)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--settings", required=True)
    ap.add_argument("--episodes", required=True)
    ap.add_argument("--mode", default="daily", choices=["daily", "watchdog", "manual"])
    ap.add_argument("--now")
    a = ap.parse_args()
    settings = json.load(open(a.settings)) or {}
    episodes = json.load(open(a.episodes)) or []
    now = datetime.fromisoformat(a.now) if a.now else datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    by_date = {}
    for e in episodes:
        by_date.setdefault(e.get("date"), []).append(e)

    today = now.astimezone(ET).date()
    horizon = {"watchdog": 2, "daily": 3, "manual": 4}[a.mode]
    checked = []
    for i in range(horizon):
        day = today + timedelta(days=i)
        slot = slot_for(day, settings)
        ds = day.isoformat()
        eps = by_date.get(ds, [])
        state = "open"
        if slot - now < timedelta(minutes=LEAD_MIN):
            state = "too_soon"
        elif any(e.get("status") in ("scheduled", "published") for e in eps):
            state = "filled"
        elif any(e.get("status") == "producing" and (now.timestamp() * 1000 - (e.get("startedAt") or 0)) < STALE_MIN * 60000 for e in eps):
            state = "in_progress"
        checked.append({"date": ds, "slot_et": slot.strftime("%Y-%m-%d %H:%M %Z"), "state": state})
        if state == "open":
            print(json.dumps({
                "target_date": ds,
                "publish_at_utc": slot.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "publish_at_et": slot.isoformat(),
                "publish_at_kst": slot.astimezone(KST).isoformat(),
                "metricool_date": slot.astimezone(KST).strftime("%Y-%m-%dT%H:%M:%S+09:00"),
                "metricool_datetime_kst": slot.astimezone(KST).strftime("%Y-%m-%dT%H:%M:%S"),
                "minutes_until": int((slot - now).total_seconds() // 60),
                "weekend": day.weekday() >= 5,
                "checked": checked,
            }))
            return
    print(json.dumps({"target_date": None, "checked": checked}))


if __name__ == "__main__":
    sys.exit(main())
