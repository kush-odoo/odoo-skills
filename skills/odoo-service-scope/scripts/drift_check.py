"""Check that every code name a guide relies on still exists on the checked-out branch.

Usage: python3 -I -B drift_check.py [guide.md ...]   (default: every scopes/*.md and SKILL.md)
Names are backticked identifiers that look like code (contain '_' or '.'): methods, fields, models,
xml ids, test names (a name `foo` also matches `test_foo`). They are looked up in the scope modules and
the community/enterprise modules they build on. Anything not found is reported with its guide line, so
you know which section to relearn. Exit 1 when something is missing. Names after a `**20.2+:**` label (up to
the next `)`, `|`, label or line end) are only expected from that version on. Lines starting with
`<!-- drift:ignore` are skipped.
"""
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from _common import roots, scopes  # noqa: E402

SKILL = pathlib.Path(__file__).resolve().parent.parent
CODE_RX = re.compile(r"`([^`\n]+)`")
TOKEN_RX = re.compile(r"[a-z_][a-z0-9_]*(?:\.[a-z_][a-z0-9_]*)*")
LABEL_RX = re.compile(r"\*\*(\d+)\.(\d+)\+:\*\*(?:\(\)|(?!\*\*\d)[^)|])*")
WORD_RX = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
SKIP = {"self", "env", "ctx", "uid", "sudo"}
ENT_EXTRA = ["timer", "web_gantt", "web_grid", "worksheet", "planning_field_service_product", "project_enterprise_hr",
             "project_forecast", "project_timesheet_forecast", "hr_holidays_gantt", "sale_subscription", "sale_renting",
             "hr_attendance_gantt", "web_map", "industry_fsm", "l10n_din5008_planning_field_service"]
ODOO_EXTRA = ["resource", "hr", "hr_timesheet", "sale_timesheet", "sale_project", "project", "hr_holidays", "mail",
              "portal", "sale", "hr_attendance", "rating", "sale_service", "project_todo", "hr_skills", "sale_management",
              "website", "stock", "repair", "sale_loyalty", "account"]
EXTS = {".py", ".xml", ".js", ".csv"}


def version():
    """(20, 1) on a saas-20.1 checkout, (20, 2) on a 20.2 master."""
    release = (roots()[1] / "odoo" / "release.py").read_text()
    return tuple(map(int, re.search(r"version_info\s*=\s*\(\D*(\d+)\D+(\d+)", release).groups()))


def index():
    ent, odoo = roots()
    dirs = [ent / m for m in sum(scopes().values(), []) + ENT_EXTRA]
    dirs += [odoo / "addons" / m for m in sum(scopes().values(), []) + ODOO_EXTRA] + [odoo / "odoo" / "addons" / "base"]
    words = set()
    for d in dirs:
        if not d.is_dir():
            continue
        for p in d.rglob("*"):
            if p.suffix in EXTS and "node_modules" not in p.parts and "lib" not in p.parts:
                words.update(WORD_RX.findall(p.read_text(errors="ignore")))
                if p.suffix in (".py", ".xml"):
                    # module.xmlid and model names as strings
                    words.update(re.findall(r"['\"]([a-z_][a-z0-9_]*\.[a-z0-9_.]+)['\"]", p.read_text(errors="ignore")))
        words.add(d.name)
    return words


def candidates(text, current):
    out = {}
    for lineno, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("<!-- drift:ignore"):
            continue
        line = LABEL_RX.sub(lambda m: m[0] if (int(m[1]), int(m[2])) <= current else "", line)
        for span in CODE_RX.findall(line):
            if "/" in span or ".py" in span or span.startswith(("--", "python", "git ")):
                continue  # paths, scripts and commands
            for tok in TOKEN_RX.findall(span):
                if tok not in SKIP and len(tok) > 3 and ("_" in tok or "." in tok):
                    out.setdefault(tok.rstrip("."), lineno)
    return out


def main():
    guides = [pathlib.Path(a) for a in sys.argv[1:]] or sorted((SKILL / "scopes").glob("*.md")) + [SKILL / "SKILL.md"]
    words, current = index(), version()
    total = 0
    for g in guides:
        names = candidates(g.read_text(), current)
        missing = []
        for n, line in names.items():
            if n in words or f"test_{n}" in words:
                continue
            if "." in n and all(part in words for part in n.split(".")):
                continue
            if n.startswith("_") or n.endswith("_"):
                # a prefix or suffix pattern such as `*_without_hr_rights`: some name must contain it
                if any(n in w for w in words):
                    continue
            missing.append((line, n))
        total += len(missing)
        print(f"{g.name}: {len(names)} names checked, " + ("OK" if not missing else f"{len(missing)} missing"))
        for line, n in sorted(missing):
            print(f"  line {line}: `{n}`")
    sys.exit(1 if total else 0)


main()
