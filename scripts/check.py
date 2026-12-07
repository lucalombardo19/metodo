#!/usr/bin/env python3
"""Step 1 of metodo: mechanical checks on text, zero tokens.

By hand:    check.py file1 [file2 ...]  -> list of defects; exits 1 if any must be fixed
As a hook:  check.py --hook             -> reads the PostToolUse JSON (Write/Edit) from stdin,
                                           checks only the text just written, exits 2 on defects
A new mistake a machine can find = one more line in BANNED, then run selftest.py.
"""
import json
import re
import sys

PROSE = (".md", ".mdx", ".txt", ".html", ".htm")
EXEMPT = ("voice.md", "/metodo/")  # banned phrases are quoted here on purpose
BANNED = [  # AI-sounding openings and closings, English and Italian
    r"in today'?s fast[- ]paced",
    r"in an ever[- ]evolving",
    r"\bdelve into\b",
    r"\bunlock the (full )?(power|potential)\b",
    r"it'?s not just [^.\n]{1,50}, it'?s\b",
    r"don'?t hesitate to (reach out|contact)",
    r"i hope this (email|message) finds you well",
    r"we'?re here for you",
    r"in un mondo sempre pi[uù]",
    r"\bche tu sia un",
    r"non [eè] solo [^.\n]{1,50}, [eè]\b",
    r"\bimmagina di\b",
    r"non esitare a contattar",
    r"siamo qui per te",
    r"[eè] la nostra missione",
]
BANNED_RE = [re.compile(b, re.IGNORECASE) for b in BANNED]
INVISIBLE = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff\u00ad]")
COMMA_E = re.compile(r",\s+ed?\s")  # Italian: no comma before "e"
EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27bf]")
EXCLAMATION = re.compile(r"(?<![<\[])!(?!\[|--|=)")
SENTENCE = re.compile(r"[^.!?:\n]+")


def defects(text, path):
    """Returns (blocking, warnings): two lists of lines ready to print."""
    prose = path.lower().endswith(PROSE)
    blocking, warnings = [], []
    for n, line in enumerate(text.split("\n"), 1):
        where = "line %d: %s" % (n, line.strip()[:90])
        if INVISIBLE.search(line):
            blocking.append("invisible character, " + where)
        if "\u2014" in line and not path.endswith("MEMORY.md"):  # the memory index uses it as a separator
            blocking.append("em dash, " + where)
        if any(b.search(line) for b in BANNED_RE):
            blocking.append("AI-sounding phrase, " + where)
        if not prose:
            continue
        if COMMA_E.search(line):
            blocking.append('", e", ' + where)
        if EXCLAMATION.search(line):
            warnings.append("exclamation mark, " + where)
        if EMOJI.search(line):
            warnings.append("emoji, " + where)
        for sentence in SENTENCE.findall(line):
            if len(sentence.split()) > 25 and "|" not in sentence:
                warnings.append("%d-word sentence, line %d: %s" % (len(sentence.split()), n, sentence.strip()[:60]))
    return blocking, warnings


def _texts(data):
    """(path, written text) from the hook JSON. Claude: Write/Edit/MultiEdit (file_path, content,
    new_string, edits). Codex: apply_patch, a patch whose added lines start with +."""
    tool_input = data.get("tool_input") or {}
    if isinstance(tool_input, str):
        tool_input = {"command": tool_input}
    patch = next((v for v in tool_input.values() if isinstance(v, str) and "*** Begin Patch" in v), "")
    if patch:
        path, lines = "", []
        for line in patch.splitlines():
            if line.startswith(("*** Add File: ", "*** Update File: ")):
                if lines:
                    yield path, "\n".join(lines)
                path, lines = line.split(": ", 1)[1].strip(), []
            elif line.startswith("+") and not line.startswith("+++"):
                lines.append(line[1:])
        if lines:
            yield path, "\n".join(lines)
        return
    pieces = [tool_input.get("content"), tool_input.get("new_string")]
    pieces += [e.get("new_string") for e in tool_input.get("edits") or [] if isinstance(e, dict)]
    yield str(tool_input.get("file_path") or ""), "\n".join(p for p in pieces if isinstance(p, str))


def hook():
    data = json.load(sys.stdin)
    found = []
    for path, text in _texts(data):
        if not text or len(text) > 500000 or any(e in path for e in EXEMPT):
            continue
        blocking, _ = defects(text, path)
        found += [(path, b) for b in blocking]
    if not found:
        return 0
    for path in dict.fromkeys(p for p, _ in found):
        print("metodo check (step 1) on %s, in the text just written:" % path, file=sys.stderr)
        for b in [b for p, b in found if p == path][:12]:
            print("- " + b, file=sys.stderr)
    print("Fix it now. If it is someone else's text copied verbatim (a quote, a client's data), "
          "leave it and say so in your report.", file=sys.stderr)
    return 2


def by_hand(paths):
    result = 0
    for path in paths:
        with open(path, encoding="utf-8", errors="replace") as f:
            blocking, warnings = defects(f.read(), path)
        print("%s: %d to fix, %d to look at" % (path, len(blocking), len(warnings)))
        for b in blocking:
            print("  FIX      " + b)
        for w in warnings:
            print("  look at  " + w)
        if blocking and not any(e in path for e in EXEMPT):
            result = 1
    return result


if __name__ == "__main__":
    if sys.argv[1:] == ["--hook"]:
        try:
            sys.exit(hook())
        except Exception:  # a broken check must never stop the work
            sys.exit(0)
    if not sys.argv[1:]:
        sys.exit(__doc__)
    sys.exit(by_hand(sys.argv[1:]))
