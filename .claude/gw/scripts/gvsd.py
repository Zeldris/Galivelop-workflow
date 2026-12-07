#!/usr/bin/env python3
# galivelop-workflow v0.10.1
"""Optional GVSDealer integration (E166), off unless `gvsd.enabled` is true in .claude/gw.json.

  python3 gvsd.py inbox           # SessionStart: `gvsd inbox --ack --json`, one line per Inbox item; never fails
  python3 gvsd.py skills-install  # gw-init / gw-update: `gvsd skills install --json`; a `conflict` is a warning

Without the key, or with enabled false, both print nothing and exit 0. Lines go to stdout (they enter the agent's
context); each warning ends with the command that fixes it. `inbox` always exits 0: any exception is one line.
Python 3.8+ standard library only.
"""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))


def settings(root):
    import config
    return config.gvsd(config.load(config.find_root(root)))


def hint(ref):
    return 'pip install "git+https://github.com/Zeldris/galivelop-shared-dealer@%s"' % ref


def run_gvsd(args, limit):
    """(document or None, problem text or None). The JSON on stdout wins over the exit code (errors are JSON too)."""
    try:
        r = subprocess.run(["gvsd"] + args, capture_output=True, text=True, timeout=limit, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return None, "timed out after %ss" % limit
    except OSError as e:
        return None, "cannot run gvsd: %s" % e
    try:
        doc = json.loads(r.stdout)
    except ValueError:
        tail = (r.stderr or r.stdout).strip().splitlines()
        return None, "exit %s: %s" % (r.returncode, tail[-1] if tail else "no output")
    if isinstance(doc, dict) and isinstance(doc.get("error"), dict):
        return None, str(doc["error"].get("code") or "error")
    return doc, None


def inbox_lines(cfg):
    if shutil.which("gvsd") is None:
        return ["gw gvsd: `gvsd` is not on the PATH, so the Inbox is not read; install it: %s" % hint(cfg["installRef"])]
    doc, problem = run_gvsd(["inbox", "--ack", "--json"], cfg["timeoutSeconds"])
    if problem:
        return ["gw gvsd: Inbox not read (%s); check it by hand: gvsd inbox --json" % problem]
    items = doc.get("items") if isinstance(doc, dict) else None
    if not isinstance(items, list):
        return ["gw gvsd: Inbox not read (unexpected output); check it by hand: gvsd inbox --json"]
    return ["gvsd inbox: %s | channel %s | from %s | %s | %s" % (
        i.get("short"), i.get("channel"), i.get("from"), i.get("title"), i.get("status")) for i in items if isinstance(i, dict)]


def skills_lines(cfg):
    if shutil.which("gvsd") is None:
        return ["gw gvsd: `gvsd` is not on the PATH, so its skills are not installed; install it: %s" % hint(cfg["installRef"])]
    doc, problem = run_gvsd(["skills", "install", "--json"], max(cfg["timeoutSeconds"], 1))
    if problem:
        if problem == "conflict":
            return ["gw gvsd: a skill folder exists without the gvsd mark and was left untouched; move or remove it, then: gvsd skills install --json"]
        return ["gw gvsd: skills not installed (%s); retry by hand: gvsd skills install --json" % problem]
    out = []
    for s in doc.get("skills", []) if isinstance(doc, dict) else []:
        if isinstance(s, dict):
            line = "gvsd skill %s: %s" % (s.get("name"), s.get("result"))
            if s.get("result") == "conflict":
                line = "gw gvsd: skill %s is in conflict (not written by gvsd), left untouched; move or remove it, then: gvsd skills install --json" % s.get("name")
            out.append(line)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", default=None)
    ap.add_argument("command", choices=("inbox", "skills-install"))
    a = ap.parse_args(argv)
    try:
        cfg = settings(a.root)
        if not cfg["enabled"]:
            return 0
        lines = inbox_lines(cfg) if a.command == "inbox" else skills_lines(cfg)
    except Exception as e:  # never blocks the start
        lines = ["gw gvsd: integration failed (%s: %s); check the config: python3 %s --root <repo> get gvsd" % (
            type(e).__name__, e, HERE / "config.py")]
    for line in lines:
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
