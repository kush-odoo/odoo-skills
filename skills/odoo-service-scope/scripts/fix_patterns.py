"""Mine recent [FIX] commits of a scope to refresh its traps list.

Usage: python3 -I -B fix_patterns.py <scope-or-module> [...] [--since "18 months ago"] [--branch origin/master] [--grep WORD]
Prints fix counts per module, counts per theme, and the fix subjects grouped by theme (newest first).
Read one fix with: git -C <enterprise> show <hash> --stat, then the diff of the file that matters.
"""
import collections
import pathlib
import re
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from _common import modules_for, roots  # noqa: E402

THEMES = {
    "access / HR rights / portal / sudo": r"access|right|portal|group|permission|sudo|\brule|public employee|without hr|non.?hr",
    "multi-company": r"compan",
    "timezone / dates": r"timezone|\btz\b|utc|dst|night|24/7|midnight|week|month",
    "calendars / leaves / flexible / attendance": r"leave|holiday|calendar|schedule|work.?hour|working|attendance|flexible|duration.based",
    "hours / percentage / rounding / uom": r"hour|percent|round|duration|precision|uom|allocated|days?\b",
    "sale / invoice / SOL": r"invoice|sale order|\bso\b|\bsol\b|order line|price|bill|remaining|subscription|rental|renting",
    "recurrence / templates / copy": r"recurr|repeat|template|copy",
    "auto plan / open shifts / assign": r"auto.?plan|open shift|assign|switch|take shift|unassign",
    "send / publish / mail / sms / whatsapp": r"send|publish|mail|notif|email|sms|whatsapp|chatter",
    "SLA / stage / rating / close": r"\bsla|stage|rating|close|deadline",
    "stock / equipment / warranty": r"stock|\blot|serial|equipment|picking|warranty|material|repair",
    "timer / assistant": r"timer|assistant|activitywatch|\baw\b|systray|suggestion",
    "gantt / grid / views / UI": r"gantt|grid|kanban|list|form|calendar view|view|button|popover|widget|mobile|ui\b",
    "map / route / geo": r"map|route|itinerar|geoloc|address|travel",
    "tests / tours / flaky": r"tour|test|flak|nondetermin|hoot",
}


def main():
    argv = sys.argv[1:]
    opt = {}
    for k in ("--since", "--branch", "--grep"):
        if k in argv:
            i = argv.index(k)
            opt[k] = argv[i + 1]
            del argv[i:i + 2]
    mods = set(modules_for(argv))
    ent, odoo = roots()
    branch = opt.get("--branch", "HEAD")
    log = subprocess.run(["git", "-C", str(ent), "log", branch, f"--since={opt.get('--since', '18 months ago')}",
                          "--no-merges", "--format=@@%h\t%ad\t%s", "--date=short", "--name-only"],
                         capture_output=True, text=True, check=True).stdout
    per_mod = collections.Counter()
    by_theme = collections.defaultdict(list)
    for block in log.split("@@")[1:]:
        head, *files = block.strip().split("\n")
        h, date, subj = head.split("\t", 2)
        if not subj.startswith("[FIX]"):
            continue
        touched = {f.split("/")[0] for f in files if f} & mods
        if not touched:
            continue
        body = re.sub(r"^\[FIX\][^:]*:\s*", "", subj).lower()
        if opt.get("--grep") and opt["--grep"].lower() not in body:
            continue
        for m in touched:
            per_mod[m] += 1
        hit = [t for t, rx in THEMES.items() if re.search(rx, body)] or ["other"]
        for t in hit:
            by_theme[t].append(f"{date} {h} {subj[:110]}")
    print("Fixes per module:", ", ".join(f"{m} {n}" for m, n in per_mod.most_common()))
    print()
    for t, rows in sorted(by_theme.items(), key=lambda kv: -len(kv[1])):
        print(f"### {t} ({len(rows)})")
        print("\n".join(rows[:25]))
        if len(rows) > 25:
            print(f"... {len(rows) - 25} more (use --grep)")
        print()


main()
