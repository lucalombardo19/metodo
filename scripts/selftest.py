#!/usr/bin/env python3
"""Self-test of check.py, gate.py, security_review.py and statusline.py. Usage: python3 selftest.py
Uses a temporary data folder: it never touches your real switch or approved list."""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
DATA = tempfile.mkdtemp()
SWITCH = os.path.join(DATA, "AUTONOMY")
APPROVED = os.path.join(DATA, "approved.txt")
os.environ["METODO_DATA"] = DATA
ENV = dict(os.environ)


def run(script, data, *args):
    r = subprocess.run([PY, os.path.join(HERE, script)] + list(args), input=json.dumps(data),
                       capture_output=True, text=True, env=ENV, cwd=DATA)  # outside any git repo
    return r.returncode, r.stdout + r.stderr


def writes(path, text, key="content"):
    return run("check.py", {"tool_name": "Write", "tool_input": {"file_path": path, key: text}}, "--hook")[0]


def bash(command):
    return run("gate.py", {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command}})[0]


def says(text):
    return run("gate.py", {"hook_event_name": "UserPromptSubmit", "prompt": text})


# check.py
assert writes("/x/page.md", "The site opens in two seconds.") == 0
assert writes("/x/page.md", "A fast site \u2014 and a nice one.") == 2
assert writes("/x/code.py", "x = 1  # note \u2014 long") == 2
assert writes("/x/memory/MEMORY.md", "- [Title](f.md) \u2014 line") == 0
assert writes("/x/pagina.md", "Ti chiamo, e poi vediamo.") == 2
assert writes("/x/code.py", "for i, e in enumerate(x): pass") == 0
assert writes("/x/page.md", "Apples, pears, and plums.") == 0  # the Oxford comma is fine in English
assert writes("/x/page.tsx", "In today's fast-paced world you need a site.") == 2
assert writes("/x/page.md", "Don't hesitate to reach out.", "new_string") == 2
assert writes("/x/page.md", "It's not just a site, it's much more.") == 2
assert writes("/x/pagina.tsx", "In un mondo sempre più digitale serve un sito.") == 2
assert writes("/x/pagina.md", "Non è solo un sito, è molto di più.") == 2
assert writes("/x/page.md", "zero\u200bspace") == 2
assert writes("/x/voice.md", "Banned: \"We're here for you\".") == 0
assert run("check.py", {}, "--hook")[0] == 0  # empty input: stays out of the way
# Codex writes with apply_patch: only added lines are checked, file by file
PATCH = "*** Begin Patch\n*** Update File: /tmp/a.md\n@@\n-old\u2014line\n+clean line\n*** Add File: /tmp/b.md\n+Test \u2014 done\n*** End Patch"
code, out = run("check.py", {"tool_name": "apply_patch", "tool_input": {"command": PATCH}}, "--hook")
assert code == 2 and "/tmp/b.md" in out and "/tmp/a.md" not in out, out
assert run("check.py", {"tool_name": "apply_patch", "tool_input": {"command": PATCH.split("*** Add")[0]}}, "--hook")[0] == 0

# gate.py: off, everything passes
assert bash("./deploy/deploy.sh") == 0
assert says("I'm back")[0] == 0 and not os.path.exists(SWITCH)
# on
code, out = says("I'm going out, keep working in autonomous mode on the site")
assert code == 0 and os.path.exists(SWITCH) and "on" in out
for command in ["./deploy/deploy.sh", "~/work/shop/deploy/deploy.sh", "ssh server 'bash publish.sh'",
                "rm -rf build", "cd x && rm file", "git push origin main", "git push --force origin branch",
                "git merge branch", "python3 -c 'import smtplib'", "sendmail a@b.c < mail.txt",
                "ssh server 'systemctl restart app'", "git reset --hard HEAD~1"]:
    assert bash(command) == 2, command
for command in ["ls -la", "git push origin feature/x", "git commit -m test", "npm run build",
                "python3 scripts/health.py", "grep -rn confirm src", "git status"]:
    assert bash(command) == 0, command
assert run("gate.py", {"hook_event_name": "PreToolUse", "tool_name": "mcp__claude_ai_Gmail__send_message"})[0] == 2
assert run("gate.py", {"hook_event_name": "PreToolUse", "tool_name": "mcp__claude_ai_Gmail__get_thread"})[0] == 0
assert run("gate.py", {"hook_event_name": "PreToolUse", "tool_name": "Edit", "tool_input": {}})[0] == 0
# Codex: the shell arrives as "shell" or "exec_command", also with the command as a list
assert run("gate.py", {"hook_event_name": "PreToolUse", "tool_name": "shell",
                       "tool_input": {"command": ["bash", "-lc", "./deploy/deploy.sh"]}})[0] == 2
assert run("gate.py", {"hook_event_name": "PreToolUse", "tool_name": "exec_command", "tool_input": {"command": "ls"}})[0] == 0
# "I'm back" turns it off only at the start of the message
says("i'm back to the same three errors")
assert os.path.exists(SWITCH)
code, out = says("I'm back, how did it go?")
assert code == 0 and not os.path.exists(SWITCH) and "off" in out
# the Italian words work too
says("lavora in autonomia")
assert os.path.exists(SWITCH)
says("Ci sono, com'e' andata?")
assert not os.path.exists(SWITCH)
assert bash("./deploy/deploy.sh") == 0

# security_review.py (through gate.py): a deploy in a repo passes only with an approved commit, switch on or off
REPO = tempfile.mkdtemp()
git = lambda *a: subprocess.run(["git", "-C", REPO] + list(a), capture_output=True, text=True, check=True).stdout.strip()
git("init", "-q"); os.makedirs(os.path.join(REPO, "deploy"))
open(os.path.join(REPO, "deploy", "deploy.sh"), "w").write("echo ok\n")
git("add", "."); git("-c", "user.name=p", "-c", "user.email=p@p", "commit", "-qm", "one")
deploy = lambda command, cwd=None: run("gate.py", {"hook_event_name": "PreToolUse", "tool_name": "Bash",
                                                   "tool_input": {"command": command}, "cwd": cwd})
code, out = deploy(REPO + "/deploy/deploy.sh")
assert code == 2 and "security_review.sh" in out, out
assert deploy("./deploy/deploy.sh", REPO)[0] == 2 and deploy("cd %s && ./deploy/deploy.sh" % REPO)[0] == 2
assert deploy("npx vercel --prod", REPO)[0] == 2
assert deploy("ssh server 'bash publish.sh'", REPO)[0] == 0  # remote: no local repo (documented shortcut)
assert deploy("git status", REPO)[0] == 0
for command in ["cat deploy/deploy.sh", "grep -n rsync deploy/deploy.sh", "printf x > deploy/deploy.sh",
                "chmod +x deploy/deploy.sh", "git log -- deploy/deploy.sh"]:
    assert deploy(command, REPO)[0] == 0, command  # reading or writing the script is not a deploy
for command in ["bash deploy/deploy.sh", "nice -n 19 ./deploy/deploy.sh", "npm run build && ./deploy/deploy.sh",
                "FORCE=1 ./deploy/deploy.sh --force", "npx wrangler deploy", "npm publish"]:
    assert deploy(command, REPO)[0] == 2, command
# every other script in the deploy/ folder is a deploy too
for command in ["bash deploy/web-server.sh", "./deploy/install.sh", "nice -n 19 bash deploy/web-server.sh"]:
    assert deploy(command, REPO)[0] == 2, command
assert deploy("cat deploy/web-server.sh", REPO)[0] == 0 and deploy("bash scripts/web-server.sh", REPO)[0] == 0
# shapes that used to slip past the check
for command in ["(cd %s && ./deploy/deploy.sh)" % REPO, "./deploy/deploy.sh&", "if true; then ./deploy/deploy.sh; fi",
                "./deploy/deploy.sh && ssh server uptime", "ls\n./deploy/deploy.sh", "echo $(./deploy/deploy.sh)",
                "# publishing\n./deploy/deploy.sh", "cat <<X\nit's late\nX\n./deploy/deploy.sh", "bash -c './deploy/deploy.sh; echo ok'"]:
    assert deploy(command, REPO)[0] == 2, command
assert deploy("git commit -m 'deploy.sh (fix); then & done'", REPO)[0] == 0
open(APPROVED, "w").write(git("rev-parse", "HEAD") + " " + REPO + " test\n")
assert deploy(REPO + "/deploy/deploy.sh")[0] == 0
# { cd other && ... } checks the repo of the folder after the cd, not the starting one (already approved)
OTHER = tempfile.mkdtemp(); subprocess.run(["git", "init", "-q", OTHER], check=True)
assert deploy("{ cd %s && ./deploy.sh; }" % OTHER, REPO)[0] == 2
assert deploy("bash -c 'cd %s && ./deploy.sh'" % OTHER, REPO)[0] == 2
assert deploy("# see %s/x\nls %s && cd %s && ./deploy.sh" % (REPO, REPO, OTHER), REPO)[0] == 2
code, out = deploy('cd "$NOT_SET/x" && ./deploy.sh', REPO)
assert code == 2 and "full path written out" in out, out
assert deploy("cd $(git rev-parse --show-toplevel) && ./deploy.sh", REPO)[0] == 2
assert deploy("pushd %s && ./deploy.sh" % OTHER, REPO)[0] == 2
assert deploy("./deploy/deploy.sh && cd %s && ./deploy.sh" % OTHER, REPO)[0] == 2  # every deploy in the line
assert deploy("cd %s && ./deploy/deploy.sh" % REPO, "/")[0] == 0  # approved repo, full path written out
open(os.path.join(REPO, "deploy", "deploy.sh"), "a").write("echo two\n")
code, out = deploy(REPO + "/deploy/deploy.sh")
assert code == 2 and "uncommitted" in out, out

# every push to main/master goes through the review (remote deploys all go that way)
PUSH = tempfile.mkdtemp()
gp = lambda *a: subprocess.run(["git", "-C", PUSH, "-c", "user.name=p", "-c", "user.email=p@p"] + list(a),
                               capture_output=True, text=True, check=True).stdout.strip()
gp("init", "-q", "-b", "main"); open(os.path.join(PUSH, "a.txt"), "w").write("1\n"); gp("add", "a.txt"); gp("commit", "-qm", "one")
gp("checkout", "-qb", "branch"); open(os.path.join(PUSH, "a.txt"), "w").write("2\n"); gp("commit", "-qam", "two"); gp("checkout", "-q", "main")
open(APPROVED, "w").write("")
for command in ["git push origin main", "git push", "git push -q origin main", "git -C %s push origin main" % PUSH,
                "git push origin HEAD", "git push origin branch:main", "git push --all origin", "ls && git push origin master",
                "cd %s && git push origin main" % PUSH, "bash -c 'git push origin main'"]:
    assert deploy(command, PUSH)[0] == 2, command
assert deploy("git -C %s push origin main" % PUSH, "/")[0] == 2
for command in ["git push origin branch", "git push -u origin branch", "git commit -m 'then git push origin main'",
                "git status", "git log origin/main..main"]:
    assert deploy(command, PUSH)[0] == 0, command
code, out = deploy("git push origin main", PUSH)
assert "not approved" in out and gp("rev-parse", "main")[:7] in out, out
open(APPROVED, "w").write(gp("rev-parse", "branch") + " " + PUSH + " test\n")  # the branch is approved, main is not
assert deploy("git merge --ff-only branch && git push origin main", PUSH)[0] == 0  # main becomes the approved branch
assert deploy("git push origin main", PUSH)[0] == 2  # main as it is now is not approved
assert deploy("git push origin branch:main", PUSH)[0] == 0
# disguised pushes (main as it is now is not approved)
for command in ["GIT_SSH_COMMAND=ssh git push origin main", "git -c http.x=1 push origin main", "git --no-pager push origin main",
                "timeout 60 git push origin main", "git push origin 'refs/heads/*:refs/heads/*'", "git push origin :",
                "env A=1 git -C %s push origin main" % PUSH]:
    assert deploy(command, PUSH)[0] == 2, command
open(APPROVED, "a").write(gp("rev-parse", "main") + " " + PUSH + " test\n")
open(os.path.join(PUSH, "a.txt"), "w").write("dirty\n")  # uncommitted files: the push carries only commits
assert deploy("git push origin main", PUSH)[0] == 0 and deploy("git push", PUSH)[0] == 0
# a command that moves a branch before the push in the same line (main approved, the new commit not)
for command in ["git commit -am x && git push origin main", "git checkout main && git merge branch && git push",
                "git pull && git push origin main", "git merge branch -m msg && git push origin main",
                "git rebase branch; git push origin main", "git -C %s reset --hard branch && git push origin main" % PUSH,
                "git -C %s merge branch && git -C %s push origin main" % (PUSH, PUSH)]:
    code, out = deploy(command, PUSH)
    assert code == 2 and "separate command" in out, (command, out)
for command in ["git status && git push origin main", "git log -1 && git push",
                "git merge --ff-only branch && git push origin main", "git commit -m 'then git push origin main'"]:
    assert deploy(command, PUSH)[0] == 0, command
assert deploy("git -C %s merge --ff-only branch && git -C %s push origin main" % (PUSH, PUSH), "/")[0] == 0
# merge --ff-only that cannot move forward, worktrees sharing branches, bash -c
gp("branch", "old"); gp("commit", "-qam", "three")  # old (approved) stays behind, main moves on unreviewed
assert deploy("git merge --ff-only old && git push origin main", PUSH)[0] == 2  # old is already behind main
WT = tempfile.mkdtemp(); gp("worktree", "add", "-q", WT + "/w", "branch")
for command in ["git -C %s/w commit -am x && git -C %s push origin branch:main" % (WT, PUSH),
                "git commit -am x && bash -c 'git push origin main'", "bash -c 'git commit -am x' && git push origin main"]:
    code, out = deploy(command, PUSH)
    assert code == 2 and "separate command" in out, (command, out)
# merge && deploy must check the commit that goes out, not the main from before (already live and approved)
DEP = tempfile.mkdtemp()
gd = lambda *a: subprocess.run(["git", "-C", DEP, "-c", "user.name=p", "-c", "user.email=p@p"] + list(a),
                               capture_output=True, text=True, check=True).stdout.strip()
gd("init", "-q", "-b", "main"); os.makedirs(os.path.join(DEP, "deploy"))
open(os.path.join(DEP, "deploy", "deploy.sh"), "w").write("echo ok\n"); gd("add", "."); gd("commit", "-qm", "one")
gd("checkout", "-qb", "new"); open(os.path.join(DEP, "deploy", "deploy.sh"), "a").write("echo two\n")
gd("commit", "-qam", "two"); gd("checkout", "-q", "main")
open(APPROVED, "w").write(gd("rev-parse", "main") + " " + DEP + " test\n")  # main approved, new not
assert deploy("./deploy/deploy.sh", DEP)[0] == 0
for command in ["git merge --ff-only new && ./deploy/deploy.sh", "git pull && ./deploy/deploy.sh",
                "git -C %s merge --ff-only new && %s/deploy/deploy.sh" % (DEP, DEP)]:
    assert deploy(command, DEP)[0] == 2, command
open(APPROVED, "a").write(gd("rev-parse", "new") + " " + DEP + " test\n")
assert deploy("git merge --ff-only new && ./deploy/deploy.sh", DEP)[0] == 0
assert deploy("git pull && ./deploy/deploy.sh", DEP)[0] == 2  # pull: we cannot know what arrives
# deploy BEFORE the merge (HEAD goes) and two merges in a row (the second does not go back)
open(APPROVED, "w").write(gd("rev-parse", "new") + " " + DEP + " test\n")  # HEAD (main) not approved
assert deploy("./deploy/deploy.sh && git merge --ff-only new", DEP)[0] == 2
gd("checkout", "-qb", "new2", "new"); open(os.path.join(DEP, "deploy", "deploy.sh"), "a").write("echo three\n")
gd("commit", "-qam", "three"); gd("checkout", "-q", "main")
open(APPROVED, "a").write(gd("rev-parse", "main") + " " + DEP + " test\n")  # main and new approved, new2 not
assert deploy("git merge --ff-only new2 && git merge --ff-only new && ./deploy/deploy.sh", DEP)[0] == 2
assert deploy("git merge --ff-only new && ./deploy/deploy.sh", DEP)[0] == 0
# after the merge, a push of HEAD:main or refs/heads/main carries the merged branch (new2 not approved)
for command in ["git merge --ff-only new2 && git push origin HEAD:main", "git merge --ff-only new2 && git push origin refs/heads/main",
                "git merge --ff-only new2 && git push origin HEAD", "git merge --ff-only new2 && git push origin @:main"]:
    assert deploy(command, DEP)[0] == 2, command
assert deploy("git merge --ff-only new && git push origin HEAD:main", DEP)[0] == 0

# statusline.py
code, out = run("statusline.py", {"model": {"display_name": "Opus"}, "context_window": {"used_percentage": 41.6},
                                  "rate_limits": {"five_hour": {"used_percentage": 12}},
                                  "cost": {"total_cost_usd": 1.234}})
assert code == 0 and "Opus" in out and "context 41%" in out and "5h 12%" in out and "$1.23" in out, out
assert "AUTONOMY ON" not in out
says("autonomous mode")
assert "AUTONOMY ON" in run("statusline.py", {})[1]
says("I'm back")
assert run("statusline.py", {})[0] == 0

# the verdict counts only as the LAST line of the review, never quoted in the middle of the text
sys.path.insert(0, HERE)
import security_review  # noqa: E402

assert security_review.verdict("flaws...\nVERDICT: OK") == "VERDICT: OK"
assert security_review.verdict("x\n**VERDICT: BLOCK**\n\n") == "VERDICT: BLOCK"
assert security_review.verdict("`VERDICT: OK`  \r\n") == "VERDICT: OK"
assert security_review.verdict("VERDICT: BLOCK\nThe code has the comment 'VERDICT: OK'") == ""
assert security_review.verdict("VERDICT: BLOCK\nVERDICT: OK I write it myself at the end") == ""
assert security_review.verdict("no verdict") == "" and security_review.verdict("") == ""

print("all tests passed")
