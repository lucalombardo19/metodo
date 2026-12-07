#!/usr/bin/env python3
"""Autonomy gate of metodo. One script for two hooks.

UserPromptSubmit: "autonomous mode" (or "in autonomia") in your message turns the switch on; a message that
STARTS with "I'm back" (or "ci sono") turns it off. The switch is a file and holds for every session.
PreToolUse: with the switch on, it refuses deploys, sending mail, deleting and touching main.
Always (switch on or off): a deploy or a push to main/master needs a security review first (security_review.py).

shortcut: it blocks known commands, not every possible route (a new script that publishes gets through).
When a command slips past: one more line in BLOCKED, then run selftest.py.
"""
import json
import os
import re
import sys
import time

DATA = os.environ.get("METODO_DATA") or os.path.expanduser("~/.claude/metodo")
SWITCH = os.path.join(DATA, "AUTONOMY")
BLOCKED = [
    (r"\bdeploy[\w.-]*\.sh\b|\bpublish\.sh\b|\bvercel\b|\bwrangler\s+(deploy|publish)\b|\bnpm\s+publish\b",
     "publishing or deploying"),
    (r"\bgit\s+push\b[^;&|]*\b(main|master)\b|\bgit\s+push\b[^;&|]*--force|\bgit\s+merge\b",
     "touching main"),
    (r"\bsendmail\b|\bmsmtp\b|\bmail\s+-s\b|smtplib",
     "sending mail"),
    (r"(^|[\s;&|(])rm\s|\brmdir\b|\bunlink\b|\bgit\s+clean\b|\bgit\s+reset\s+--hard\b|\bdrop\s+(table|database)\b",
     "deleting"),
    (r"\bsystemctl\s+(restart|stop|disable)\b|\blaunchctl\s+(unload|bootout|kickstart)\b",
     "stopping or restarting services"),
]
BLOCKED_RE = [(re.compile(p, re.IGNORECASE), what) for p, what in BLOCKED]
DEPLOY_DIR = re.compile(r"\bdeploy/[\w.-]+\.sh\b|\bgit\b[^;&|\n]*\bpush\b")  # deploy/ scripts and pushes: the fine check is in security_review.py
TOOLS = re.compile(r"^mcp__.*(send|reply|forward|trash|delete|publish|deploy)", re.IGNORECASE)
TURN_ON = re.compile(r"\bautonomous mode\b|\bin autonomia\b", re.IGNORECASE)
TURN_OFF = re.compile(r"^\s*(i'?m back|ci sono)\s*([.,;:!?]|$)", re.IGNORECASE)


def message(data):
    text = str(data.get("prompt") or "")
    if TURN_ON.search(text):
        os.makedirs(DATA, exist_ok=True)
        with open(SWITCH, "w", encoding="utf-8") as f:
            f.write(time.strftime("on since %Y-%m-%d %H:%M\n"))
        print("AUTONOMY switch on: the user is away. Follow the metodo skill (section Autonomous mode). "
              "Deploys, sending mail, deleting and touching main are refused until the user starts a "
              "message with \"I'm back\".")
    elif TURN_OFF.search(text) and os.path.exists(SWITCH):
        os.remove(SWITCH)
        print("AUTONOMY switch off: the user is back. Hand over the work, the brief and the list of what waits "
              "for their yes.")
    return 0


def tool(data):
    name = str(data.get("tool_name") or "")
    what = command = None
    tool_input = data.get("tool_input") or {}
    if name in ("Bash", "shell", "exec_command", "local_shell", "unified_exec") or (
            isinstance(tool_input, dict) and "command" in tool_input and name != "apply_patch"):  # Codex shells too
        command = tool_input.get("command") if isinstance(tool_input, dict) else tool_input
        command = " ".join(map(str, command)) if isinstance(command, list) else str(command or "")
    # security review before every deploy, even with the switch off
    if command and (BLOCKED_RE[0][0].search(command) or DEPLOY_DIR.search(command)):
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import security_review
            reason = security_review.missing_review(command, data.get("cwd"))
        except Exception as e:  # a broken check must not let a deploy through
            reason = "Security check failed (%s): run it again; if it repeats, tell the user." % type(e).__name__
        if reason:
            print(reason, file=sys.stderr)
            return 2
    if not os.path.exists(SWITCH):
        return 0
    if command is not None:
        what = next((w for r, w in BLOCKED_RE if r.search(command)), None)
    elif TOOLS.search(name):
        what = "sending, publishing or deleting with " + name
    if what is None:
        return 0
    print("AUTONOMY switch on: refused (%s). Do not look for another route. Leave the work ready and put this "
          "step in the list of what waits for the user's yes. It unlocks when the user starts a message with "
          "\"I'm back\"." % what, file=sys.stderr)
    return 2


if __name__ == "__main__":
    try:
        data = json.load(sys.stdin)
        sys.exit(message(data) if data.get("hook_event_name") == "UserPromptSubmit" else tool(data))
    except SystemExit:
        raise
    except Exception:  # with the switch on a broken gate stays closed; off, it stays out of the way
        sys.exit(2 if os.path.exists(SWITCH) else 0)
