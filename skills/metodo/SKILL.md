---
name: metodo
description: >-
  A working method for Claude Code: a short "GOT IT" brief that waits for the user's yes, a first sample before
  the rest, the user's voice for texts, three steps of checks before saying "done", a gate for autonomous mode.
  Use BEFORE any work whose result someone outside will see (client, prospect, public), that creates something
  new or that takes more than about 15 minutes. Use also when the user writes "brief", "autonomous mode",
  "I'm back" or says a piece of work is not what they wanted.
---

# metodo

The user writes freely. Your job is to bring misunderstandings to the surface before the work is spent.
`<plugin>` below is the plugin folder: the base directory of this skill without the final `/skills/metodo`.
Call the scripts by that absolute path, never from the project folder.

## 1. Brief, before touching anything
It triggers if at least one holds: someone outside will see the result, something new gets created (not the
fix of a point the user showed you), the work takes more than about 15 minutes.
"go straight" skips it. "brief" forces it.
Plain text, never a code block: it must wrap on a phone. A line with nothing to say is left out.

> **GOT IT**: what I do and for whom, in one line.
>
> **I deliver**
> - what, where, in what state (local, draft, branch)
>
> **Done well**
> - things that can be checked, 4 at most
>
> **I won't touch**: ...
>
> **Missing**: material, photos, data I don't have
>
> **Questions**: how many, I'll ask them one at a time

For texts add **The point** (one sentence) and **Reader's next step** (the one thing they must do).
A line you don't know is a question: do not make it up. Questions only if they change the work, 3 at most.
After the block ask them one at a time with the AskUserQuestion tool, the recommended choice first.
With no questions end with "Shall I start?". Either way, stop and wait for the yes.

## 2. While working
- **Sample first.** Several similar pieces (pages, emails, posts, screens): finish the first one well, show it,
  wait for the ok, then do the others.
- **Texts a person reads.** Write them yourself, never with a smaller or local model. If there is a voice file
  (`voice.md` in the project or in `~/.claude/`), read it first: tone, banned phrases, before and after pairs.
- **Images.** AI is fine: 4-6 variants, discard the flawed ones yourself (hands, lettering, plastic skin,
  impossible light), show the user a single contact sheet. They choose.

## 3. Before saying "done": three steps
1. **Mechanical, always, zero tokens.** A hook checks every file you write: em dash, AI-sounding openings and
   closings, invisible characters, the Italian ", e". Before handing over run also `python3 <plugin>/scripts/check.py <file>`:
   it adds exclamation marks, emoji, long sentences. Broken links, phone width, tests and metadata stay with the
   project's own tools.
2. **Reread, always.** The "Done well" lines of the brief one by one, with the proof next to each (command output,
   screenshot). A sentence that needs reading twice gets rewritten.
3. **Reviewer, only if it goes to a client or to production.** One Sonnet subagent, only one, that gets brief and
   result (not the conversation) and looks for what is wrong.
   Code going to production, or the end of a big session: also `<plugin>/scripts/security_review.sh <repo>` for every repo
   touched. A hook refuses a deploy, or a push to main or master, of a commit that has not been reviewed.

In the report say what you checked and what you did not.

**Then the lesson, always.** At most ONE per piece of work, and only with proof: signal (the shape of the
situation), lesson (what to do, checkable), proof (date and fact: the user's words, an output, a commit),
confidence. A single result or several mixed causes are not enough: then "no lesson", a valid answer.
1. Look in the memory first: if a note on the same point exists, update it with a **Proof:** line, do not add one.
2. Learned together with the user (their correction or decision) = write it now as a memory note.
3. Learned alone (our mistake, a test, a deploy) = first ask the user with AskUserQuestion, the whole lesson in
   the text; write it only on their yes.
4. The last line of the report is `Lesson: <title>` or `Lesson: none (<why>)`.

## 4. Autonomous mode
When the user says "autonomous mode": brief all the same, with your choices in an **I chose** line. Work on what
can be undone (local, a separate branch, drafts). Stop before sending, publishing, going to production, deleting.
When they say "I'm back" hand over the work, the brief and the list of what waits for their yes.
The switch is automatic: "autonomous mode" (or "in autonomia") in a user message turns it on, a message that
starts with "I'm back" (or "ci sono") turns it off. While on, a hook refuses deploys, sending mail, deleting and
changes to main (`<plugin>/scripts/gate.py`). If a command is refused, do not look for another route.

## 5. When the user says it's not right
Name the step that failed (brief, sample, voice, check). A mechanical mistake a machine can find: propose one more
line for the check. A mistake of tone: a before and after pair in the voice file. Only what fits neither becomes a
memory note.
