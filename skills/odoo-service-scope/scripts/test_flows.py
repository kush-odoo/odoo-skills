"""Reverse-engineer behaviour from tests and tours: what each test does, which actions it drives, what it asserts.

Usage: python3 -I -B test_flows.py <scope-or-module> [...] [--full] [--grep WORD]
  default: one line per test (class.method: docstring or name; actions called; fields asserted)
  --full:  adds the leading comment block of each test
  --grep:  keep only tests whose name/doc/actions/fields mention WORD (case-insensitive)
Read-only. Stdlib only.
"""
import ast
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from _common import module_dir, modules_for  # noqa: E402

ACTION_RX = re.compile(r"^(action_|button_|_action_|_cron|_send|_compute|_inverse|_onchange|assign|unassign|split|copy|auto_plan|"
                       r"plan_|publish|write$|create$|unlink$|_sla|_generate|_prepare|_validate|_timesheet|_planning|_get_|"
                       r"grid_|schedule|reschedule|web_gantt|get_gantt|start_tour|_render)")


def _name(node):
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Name):
        return node.id
    return None


def scan_test(fn, src_lines, full):
    doc = ast.get_docstring(fn) or ""
    actions, fields, users, contexts = [], [], set(), set()
    for n in ast.walk(fn):
        if isinstance(n, ast.Call):
            name = _name(n.func)
            if name and ACTION_RX.match(name) and name not in actions:
                actions.append(name)
            if name in ("with_user", "with_company"):
                for a in n.args:
                    if _name(a):
                        users.add(f"{name}({_name(a)})")
            if name == "with_context":
                for kw in n.keywords:
                    if kw.arg:
                        contexts.add(kw.arg)
            if name and name.startswith("assert"):
                for a in n.args[:1]:
                    if isinstance(a, ast.Attribute) and a.attr not in fields:
                        fields.append(a.attr)
            if name == "mute_logger" or name == "freeze_time":
                users.add(name)
    for d in fn.decorator_list:
        dn = _name(d.func if isinstance(d, ast.Call) else d)
        if dn in ("users", "freeze_time", "mute_logger", "warmup"):
            users.add(f"@{dn}")
    comment = []
    if full:
        for line in src_lines[fn.body[0].lineno - 1: fn.body[0].lineno + 6]:
            s = line.strip()
            if s.startswith("#"):
                comment.append(s.lstrip("# "))
    return doc.split("\n")[0], actions[:10], fields[:10], sorted(users), sorted(contexts), comment


def scan_python(mod, d, full, grep):
    out = []
    for p in sorted((d / "tests").rglob("*.py")) if (d / "tests").is_dir() else []:
        src = p.read_text(errors="ignore")
        try:
            tree = ast.parse(src)
        except SyntaxError:
            continue
        lines = src.splitlines()
        for cls in [n for n in tree.body if isinstance(n, ast.ClassDef)]:
            bases = ",".join(filter(None, (_name(b) for b in cls.bases)))
            tags = []
            for dec in cls.decorator_list:
                if isinstance(dec, ast.Call) and _name(dec.func) == "tagged":
                    tags = [a.value for a in dec.args if isinstance(a, ast.Constant)]
            rows = []
            for fn in [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test")]:
                doc, actions, fields, users, ctx, comment = scan_test(fn, lines, full)
                blob = " ".join([fn.name, doc, *actions, *fields, *ctx]).lower()
                if grep and grep not in blob:
                    continue
                row = f"  - `{fn.name}` :{fn.lineno}" + (f" — {doc}" if doc else "")
                extra = []
                if actions:
                    extra.append("drives " + ", ".join(actions))
                if fields:
                    extra.append("asserts " + ", ".join(fields))
                if users:
                    extra.append(" ".join(users))
                if ctx:
                    extra.append("ctx " + ",".join(ctx))
                if extra:
                    row += "\n      " + "; ".join(extra)
                if comment:
                    row += "\n      # " + " / ".join(comment)
                rows.append(row)
            if rows:
                rel = p.relative_to(d)
                out.append(f"- **{cls.name}**({bases}) `{rel}`" + (f" tags {tags}" if tags else ""))
                out.extend(rows)
    return out


TOUR_RX = re.compile(r"""registry\.category\(\s*["']web_tour\.tours["']\s*\)\s*\.add\(\s*["']([\w.\-]+)["']""")
STEP_RX = re.compile(r"""(trigger|content)\s*:\s*(`[^`]*`|"[^"]*"|'[^']*')""")


def scan_tours(d, grep):
    out = []
    files = list((d / "static").rglob("*.js")) if (d / "static").is_dir() else []
    for p in sorted(files):
        src = p.read_text(errors="ignore")
        names = TOUR_RX.findall(src)
        if not names:
            continue
        steps = []
        for kind, val in STEP_RX.findall(src):
            v = val.strip("`\"'")
            if kind == "content":
                v = re.sub(r"<[^>]+>", "", v)
            steps.append(("» " if kind == "content" else "") + v[:90])
        if grep and grep not in (" ".join(names) + " ".join(steps)).lower():
            continue
        out.append(f"- tour **{', '.join(names)}** `{p.relative_to(d)}` ({len(steps)} steps)")
        out.extend(f"    {s}" for s in steps[:40])
        if len(steps) > 40:
            out.append(f"    ... {len(steps) - 40} more")
    return out


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    full = "--full" in sys.argv
    grep = None
    if "--grep" in sys.argv:
        grep = sys.argv[sys.argv.index("--grep") + 1].lower()
        args = [a for a in args if a.lower() != grep]
    for mod in modules_for(args):
        d = module_dir(mod)
        if not d:
            print(f"## {mod}: not on this branch\n")
            continue
        py = scan_python(mod, d, full, grep)
        tours = scan_tours(d, grep)
        hoot = len(list((d / "static" / "tests").rglob("*.test.js"))) if (d / "static" / "tests").is_dir() else 0
        print(f"## {mod}  ({sum(1 for r in py if r.startswith('  - '))} py tests shown, {hoot} HOOT files)")
        print("\n".join(py + tours) or "(no tests)")
        print()


main()
