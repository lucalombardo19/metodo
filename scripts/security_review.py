#!/usr/bin/env python3
"""Security review before a deploy. gate.py calls it, so it holds for Claude and Codex alike.

A deploy goes through only if the repo's commit is in approved.txt: security_review.sh writes it there when Claude
has reread the changes since the last review and found no high or critical flaws.

Every `git push` that carries main or master counts as a deploy too: the commit landing on main must be approved.
That covers remote deploys (`ssh server '... git pull && publish.sh'`), which all go through the push.
shortcut: the repo is taken from the paths in the command or from the current folder; a script launched only
remotely without a push first (code already on GitHub) gets through.
"""
import os
import re
import shlex
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("METODO_DATA") or os.path.expanduser("~/.claude/metodo")
APPROVED = os.path.join(DATA, "approved.txt")
SCRIPT = os.path.join(HERE, "security_review.sh")


PREFIXES = {"nice", "-n", "time", "env", "exec", "bash", "sh", "zsh", "npx", "-c", "-lc", "nohup",
            "then", "do", "else", "{", "!"}
DEPLOY_SCRIPT = re.compile(r"^(deploy[\w.-]*|publish)\.sh$", re.IGNORECASE)


def _commands(command):
    """The single commands of the line, already split into words. ( ) ; & | and newlines split, but not inside quotes."""
    try:
        lex = shlex.shlex(command.replace("\n", " ; "), posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        lex.commenters = ""  # a # must not hide the rest of the line
        words = list(lex)
    except ValueError:  # unclosed quotes: a rough split beats letting it through
        words = re.sub(r"([;&|()])", r" \1 ", command.replace("\n", " ; ")).split()
    commands, current, file_next = [], [], False
    for w in words:
        if w and set(w) <= set("();<>|&"):
            if set(w) & set("<>"):  # redirection: the next word is a file, the command goes on
                file_next = True
                continue
            if current:
                commands.append(current)
            current = []
        elif file_next:
            file_next = False
        else:
            current.append(w)
    return commands + ([current] if current else [])


def is_deploy(command):
    """True only if a piece of the line RUNS a deploy: reading or writing the script does not count."""
    for words in _commands(command):
        inner = _shell_c(words)  # bash -c "...; ./deploy.sh": look inside the string
        if inner and is_deploy(inner):
            return True
        words = [w for w in words if w not in PREFIXES and not w.isdigit() and not re.match(r"^\w+=", w)]
        if not words:
            continue
        path = words[0].strip("`")
        first, after = os.path.basename(path), words[1:2]
        # every .sh script in a deploy/ folder counts too (web-server.sh, install.sh)
        in_deploy = first.endswith(".sh") and os.path.basename(os.path.dirname(path)) == "deploy"
        if DEPLOY_SCRIPT.match(first) or in_deploy or first == "vercel" or (first in ("wrangler", "npm") and after and after[0] in ("deploy", "publish")):
            return True
    return False


def verdict(text):
    """The review's verdict: ONLY the last non-empty line, exact (bold and backticks removed). A 'VERDICT: OK'
    quoted in the middle of the text, or after the real verdict, does not count."""
    lines = [r.strip().strip("*`").strip() for r in text.splitlines() if r.strip()]
    last = lines[-1] if lines else ""
    return last if last in ("VERDICT: OK", "VERDICT: BLOCK") else ""


def _git(folder, *args):
    r = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", folder] + list(args), capture_output=True, text=True, timeout=5)
    return r.stdout.strip() if r.returncode == 0 else None


def _shell_c(words):
    """The string after bash|sh|zsh -c, or None."""
    for i, w in enumerate(words[:-1]):
        if w in ("-c", "-lc") and i and os.path.basename(words[i - 1]) in ("bash", "sh", "zsh"):
            return words[i + 1]
    return None


# shortcut: a cd inside a (subshell) still counts after the parenthesis; enough for honest mistakes, not for someone trying to dodge it.
UNKNOWN = "?"  # a cd to a folder we cannot read ($VAR not set, $(...), folder that does not exist)


def repos_of_command(command, cwd):
    """The repos of every command that deploys: their paths, then the folder after the cds before them."""
    base, repos = cwd, []
    for words in _commands(command):
        inner = _shell_c(words)  # before removing prefixes: bash and -c are among them
        if inner and is_deploy(inner):
            repos += repos_of_command(inner, base) if base != UNKNOWN else [UNKNOWN]
            continue
        while words and words[0] in PREFIXES:  # { cd site && ...  /  then cd site
            words = words[1:]
        if words[:1] == ["popd"]:
            base = UNKNOWN
        elif words[:1] in (["cd"], ["pushd"]) and len(words) > 1 and base != UNKNOWN:
            target = os.path.join(base, os.path.expanduser(os.path.expandvars(words[1])))
            base = target if "$" not in target and os.path.isdir(target) else UNKNOWN
        elif words and is_deploy(shlex.join(words)):
            if base == UNKNOWN:
                repos.append(UNKNOWN)
                continue
            for c in [os.path.join(base, os.path.expanduser(w)) for w in words if "/" in w or w.endswith(".sh")] + [base]:
                c = c if os.path.isdir(c) else os.path.dirname(c)
                root = _git(c, "rev-parse", "--show-toplevel") if os.path.isdir(c) else None
                if root:
                    repos.append(root)
                    break
    return repos


MAIN_BRANCHES = ("main", "master")


MOVERS = {"commit", "checkout", "switch", "merge", "pull", "rebase", "reset", "cherry-pick", "revert", "am", "branch",
          "update-ref", "fetch", "stash", "restore", "worktree"}  # subcommands that can move HEAD or a branch
WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env"}


def _git_cmd(words, base):
    """(folder, subcommand, args) of a git command, with prefixes, VAR=..., timeout and global options removed
    (GIT_SSH_COMMAND=x git push, git -c k=v push, timeout 60 git push must not slip through). Otherwise None."""
    w = list(words)
    while w and (w[0] in PREFIXES or w[0] == "timeout" or re.match(r"^\w+=", w[0]) or re.match(r"^[\d.]+[smhd]?$", w[0])
                 or (w[0].startswith("-") and len(w) > 1 and os.path.basename(w[1]) != "git" and w[0] != "-C")):
        w = w[1:]
    if not w or os.path.basename(w[0]) != "git":
        return None
    w, folder = w[1:], base
    while w and w[0].startswith("-"):
        option = w[0].split("=", 1)[0]
        if option in ("--git-dir", "--work-tree"):  # repo chosen elsewhere: we cannot read it
            folder = UNKNOWN
        if w[0] == "-C" and len(w) > 1:
            folder = UNKNOWN if folder == UNKNOWN or "$" in w[1] else os.path.join(folder, os.path.expanduser(w[1]))
        w = w[2:] if option in WITH_VALUE and "=" not in w[0] else w[1:]  # -c k=v, --git-dir x: two words
    return (folder, w[0], w[1:]) if w else None


def _push_to_main(folder, push_args):
    """For a `git push` that carries main or master: (repo, local ref being pushed). Otherwise None."""
    options = [a for a in push_args if a.startswith("-")]
    args = [a for a in push_args if not a.startswith("-")]
    if folder == UNKNOWN:
        return (UNKNOWN, None)
    root = _git(folder, "rev-parse", "--show-toplevel") if os.path.isdir(folder) else None
    if not root:
        return None
    every = (next((r for r in MAIN_BRANCHES if _git(root, "rev-parse", "--verify", "-q", r)), None) or "main")
    if "--all" in options or "--mirror" in options or "--branches" in options:
        return (root, every)
    for spec in args[1:]:  # after the remote: refspec  branch | src:dst | +src:dst
        if "*" in spec or spec.lstrip("+") == ":":  # refs/heads/*:refs/heads/* or ":" update main too
            return (root, every)
        src, _, dst = spec.lstrip("+").partition(":")
        name = (dst or src).split("/")[-1]
        if name == "HEAD":  # git push origin HEAD: the current branch
            name = src = _git(root, "branch", "--show-current") or "HEAD"
        if name in MAIN_BRANCHES:
            return (root, src or None)
    if len(args) <= 1:  # git push [remote]: the current branch goes
        current = _git(root, "branch", "--show-current")
        if current in MAIN_BRANCHES:
            return (root, current)
    return None


MOVED = "moved"  # instead of the commit: in the line, before the push, a git command moves a branch


def _repo_id(folder):
    """The common .git folder: the worktrees of a repo share its branches."""
    if folder == UNKNOWN or not os.path.isdir(folder):
        return None
    return _git(folder, "rev-parse", "--path-format=absolute", "--git-common-dir")


def _pushes(command, cwd, state=None):
    """(repo, commit) of every push to main/master in the line. Only `git merge --ff-only <branch>` before the push
    can be read (main becomes that branch); any other git command that moves a branch before the push = MOVED
    (git commit -am x && git push origin main would carry an unreviewed commit to main)."""
    base, out = cwd, []
    state = state if state is not None else ({}, set())  # shared with the bash -c in the line
    merged, moved = state
    for words in _commands(command):
        inner = _shell_c(words)
        if inner:
            out += _pushes(inner, base, state) if base != UNKNOWN else [(UNKNOWN, None)]
            continue
        w = list(words)
        while w and w[0] in PREFIXES:
            w = w[1:]
        g = _git_cmd(words, base)
        if w[:1] == ["popd"]:
            base = UNKNOWN
        elif w[:1] in (["cd"], ["pushd"]) and len(w) > 1 and base != UNKNOWN:
            target = os.path.join(base, os.path.expanduser(os.path.expandvars(w[1])))
            base = target if "$" not in target and os.path.isdir(target) else UNKNOWN
        elif g and g[1] == "push":
            found = _push_to_main(g[0], g[2])
            if found:
                root, ref = found
                if root == UNKNOWN:
                    out.append((UNKNOWN, None))
                elif _repo_id(root) in moved or UNKNOWN in moved:
                    out.append((root, MOVED))
                else:
                    name = _git(root, "branch", "--show-current") if ref in ("HEAD", "@") else \
                        re.sub(r"^(refs/)?heads/", "", ref or "")  # HEAD:main, refs/heads/main
                    m = merged.get((_repo_id(root), name))
                    out.append((root, m or (_git(root, "rev-parse", ref) if ref else None)))
        elif g and g[1] in MOVERS:
            root = _repo_id(g[0])
            others = [a for a in g[2] if not a.startswith("-")]
            simple = g[1] == "merge" and len(others) == 1 and set(g[2]) - set(others) <= {"--ff-only", "-q", "--quiet"} \
                and "--ff-only" in g[2]
            # it really moves forward only if HEAD is in the branch's history ("Already up to date" would leave the new commit)
            current = _git(g[0], "branch", "--show-current") if root else None
            start = merged.get((root, current)) or "HEAD"  # after a first merge the branch is already there
            forward = simple and root and subprocess.run(
                ["git", "-c", "core.fsmonitor=false", "-C", g[0], "merge-base", "--is-ancestor", start, others[0]], capture_output=True, timeout=5).returncode == 0
            if forward:
                merged[(root, current)] = _git(g[0], "rev-parse", others[0])
            else:
                moved.add(root or UNKNOWN)
    return out


def _approved(commit):
    try:
        with open(APPROVED, encoding="utf-8") as f:
            return bool(commit) and any(line.split(" ", 1)[0] == commit for line in f)
    except FileNotFoundError:
        return False


def missing_review(command, cwd=None):
    """None if the deploy (or the push to main/master) may go, otherwise the reason to show whoever runs it."""
    cwd = cwd or os.getcwd()
    state = ({}, set())  # merged branches and repos with moved branches in the line
    pushes = _pushes(command, cwd, state)
    merged, moved = state
    if is_deploy(command):
        for repo in dict.fromkeys(repos_of_command(command, cwd)):
            if repo != UNKNOWN and (_repo_id(repo) in moved or UNKNOWN in moved):
                return ("Security review: in the same line as the deploy of %s a git command moves a branch "
                        "(pull, commit, checkout, merge without --ff-only...): I cannot tell which commit will go out. "
                        "Run those commands first, then the deploy as a separate command." % repo)
            m = merged.get((_repo_id(repo), _git(repo, "branch", "--show-current"))) if repo != UNKNOWN else None
            # merge --ff-only branch && deploy: the branch goes; deploy && merge: HEAD goes. Both must pass.
            reason = _missing_for(repo) or (_missing_for(repo, m) if m else None)
            if reason:
                return reason
    for repo, commit in pushes:
        if repo == UNKNOWN:
            return _missing_for(UNKNOWN)
        if commit == MOVED:
            return ("Security review: in the same line, before the push to main/master of %s, a git command moves a "
                    "branch (commit, checkout, pull, rebase, reset, merge without --ff-only...): I cannot tell which "
                    "commit will go out. Run those commands first, then the push as a separate command (it passes if "
                    "the commit is approved by `%s`)." % (repo, SCRIPT))
        if not _approved(commit):
            return ("Security review missing: the push carries commit %s to main/master of %s, and it is not approved "
                    "(every push to main/master goes through the review). Run `%s <folder with the commit>` first "
                    "(the branch's worktree or the repo), then try again. Do not look for another route and do not "
                    "write to the approved list yourself." % ((commit or "?")[:7], repo, SCRIPT))
    return None


def _missing_for(repo, commit=None):
    if repo == UNKNOWN:
        return ("Security review: I cannot tell which folder the deploy starts in (cd with a variable, with $(...) "
                "or to a folder that does not exist). Run it again with the full path written out.")
    if _git(repo, "status", "--porcelain", "--untracked-files=no"):
        return ("Security review: %s has uncommitted changes. Commit, then run `%s %s` and try the deploy again."
                % (repo, SCRIPT, repo))
    head = commit or _git(repo, "rev-parse", "HEAD")
    if _approved(head):
        return None
    return ("Security review missing for %s (commit %s). Run `%s %s` first: Claude rereads the changes since the "
            "last review (a few minutes). If it says OK, run the deploy again; if it finds high or critical flaws, "
            "fix them first. Do not look for another route and do not write to the approved list yourself."
            % (repo, (head or "?")[:7], SCRIPT, repo))


if __name__ == "__main__":
    import sys
    if sys.argv[1:2] == ["--verdict"] and len(sys.argv) == 3:  # used by security_review.sh
        with open(sys.argv[2], encoding="utf-8", errors="replace") as f:
            print(verdict(f.read()))
