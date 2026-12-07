#!/usr/bin/env python3
"""Claude Code status line: model, context used, 5-hour limit with reset time, week, cost, autonomy switch.

Reads the JSON Claude Code passes on stdin and shows only the fields it finds.
"""
import json
import os
import sys
import time

DATA = os.environ.get("METODO_DATA") or os.path.expanduser("~/.claude/metodo")

try:
    data = json.load(sys.stdin)
except Exception:
    data = {}


def field(*keys):
    x = data
    for k in keys:
        x = x.get(k) if isinstance(x, dict) else None
    return x


parts = []
model = field("model", "display_name")
if model:
    parts.append(str(model))
context = field("context_window", "used_percentage")
if isinstance(context, (int, float)):
    parts.append("context %d%%" % context)
five_hours = field("rate_limits", "five_hour", "used_percentage")
if isinstance(five_hours, (int, float)):
    reset = field("rate_limits", "five_hour", "resets_at")
    until = time.strftime(" until %H:%M", time.localtime(reset)) if isinstance(reset, (int, float)) else ""
    parts.append("5h %d%%%s" % (five_hours, until))
week = field("rate_limits", "seven_day", "used_percentage")
if isinstance(week, (int, float)):
    parts.append("week %d%%" % week)
cost = field("cost", "total_cost_usd")
if isinstance(cost, (int, float)):
    parts.append("about $%.2f" % cost)
if os.path.exists(os.path.join(DATA, "AUTONOMY")):
    parts.append("AUTONOMY ON")
print(" | ".join(parts))
