# metodo

A working method for Claude Code, packaged as a plugin.
It was born from a simple problem: the work gets done, but it is not what you had in mind.
metodo brings misunderstandings to the surface before the work is spent, then checks the result before Claude says "done".

[Leggimi in italiano](LEGGIMI.md)

## What you get

- **A skill** (`/metodo:metodo`, also picked up on its own) with the method:
  1. a short **GOT IT** brief that waits for your yes, with open questions asked one at a time;
  2. a **first sample** before doing many similar pieces;
  3. **three steps of checks** before "done": mechanical, reread against the brief, an independent reviewer for client or production work;
  4. **one lesson at most** per piece of work, and only with proof;
  5. **autonomous mode** with a gate.
- **A text check** (hook after every Write or Edit): em dash, AI-sounding openings and closings in English and Italian, invisible characters, the Italian ", e".
- **An autonomy gate** (hook before Bash and MCP tools): say "autonomous mode" and it refuses deploys, sending mail, deleting and touching main until a message of yours starts with "I'm back".
- **A security review before every deploy** (same hook, always on): a deploy script, `vercel`, `wrangler deploy`, `npm publish` or a `git push` to main or master passes only if the commit has been reviewed. The review is `scripts/security_review.sh <repo>`: Claude Sonnet rereads the changes since the last approved commit in read-only mode and ends with `VERDICT: OK` or `VERDICT: BLOCK`.
- **A status line** (optional, set it up by hand): model, context used, 5-hour limit with its reset time, week, cost, `AUTONOMY ON`.

## Install

Inside Claude Code:

```
/plugin marketplace add lucalombardo19/metodo
/plugin install metodo@lucalombardo19
```

You need `python3` and `git` on your PATH. The security review also needs a recent `claude` command.

### Status line (optional)

A plugin cannot set the status line, so copy the script and point your settings at it:

```
curl -o ~/.claude/metodo-statusline.py https://raw.githubusercontent.com/lucalombardo19/metodo/v1.0.0/scripts/statusline.py
```

Then in `~/.claude/settings.json`:

```json
{ "statusLine": { "type": "command", "command": "python3 ~/.claude/metodo-statusline.py" } }
```

## How to use it

| You write | What happens |
|---|---|
| a normal request for new work | Claude sends the GOT IT brief and waits |
| "go straight" | no brief |
| "brief" | brief even for a small job |
| "autonomous mode" | the gate turns on, Claude works only on what can be undone |
| a message starting with "I'm back" | the gate turns off, Claude hands over the work and what waits for your yes |

The Italian words work too: "vai diretto", "in autonomia", "ci sono".

If you keep a voice file (`voice.md` in the project or in `~/.claude/`), Claude reads it before writing texts that people will read.

## Where the state lives

`~/.claude/metodo/`: the `AUTONOMY` switch, `approved.txt` (reviewed commits) and `security-log/` (the review reports).
Set `METODO_DATA` to use another folder.
Never write to `approved.txt` by hand: that is the whole point of the review.

## Limits, said plainly

- The gate blocks **known** commands. A new script that publishes or deletes in another way gets through. It catches honest mistakes, it does not stop someone trying to get around it.
- A deploy launched only on a remote server, without a push first, is not seen.
- The first review of a repo rereads only the last 7 days. For older code run a full audit once.
- Every review spends Sonnet tokens: a few minutes and a small diff for normal commits.
- Every push to main or master waits for a review. If you push to main many times a day, review once and push the approved commit.
- The ", e" rule is about Italian. In English the Oxford comma is fine and is not flagged.

## Test

```
python3 <plugin folder>/scripts/selftest.py
```

It uses a temporary folder and never touches your real switch or approved list.

## License

MIT. Made by [lucalombardo19](https://github.com/lucalombardo19).
