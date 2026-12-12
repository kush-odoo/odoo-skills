"""Module map of a scope on the checked-out branch, and who overrides what.

Usage:
  python3 -I -B scope_map.py <scope> [...]          modules, depends (in/out of scope), models, size, tests
  python3 -I -B scope_map.py <scope> --overrides    methods defined in 2+ modules of the scope, with every file:line
  python3 -I -B scope_map.py --method NAME          every `def NAME(` in odoo and enterprise, with file:line
Read-only. Stdlib only.
"""
import ast
import collections
import pathlib
import re
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from _common import module_dir, modules_for, roots, scopes  # noqa: E402


def models_of(d):
    new, inh = set(), set()
    for p in d.rglob("*.py"):
        if {"tests", "migrations", "upgrades"} & set(p.parts):
            continue
        try:
            tree = ast.parse(p.read_text(errors="ignore"))
        except SyntaxError:
            continue
        for c in [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]:
            a = {}
            for st in c.body:
                if isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name):
                    try:
                        a[st.targets[0].id] = ast.literal_eval(st.value)
                    except Exception:
                        pass
            i = a.get("_inherit") or []
            i = [i] if isinstance(i, str) else list(i)
            if a.get("_name") and a["_name"] not in i:
                new.add(a["_name"])
            inh.update(i)
    return sorted(new), sorted(inh - new)


def overview(mods):
    inscope = set(mods)
    for m in mods:
        d = module_dir(m)
        if not d:
            print(f"- {m}: NOT ON THIS BRANCH")
            continue
        man = ast.literal_eval((d / "__manifest__.py").read_text())
        deps = man.get("depends", [])
        new, inh = models_of(d)
        ntest = len(re.findall(r"^\s+def test_", "\n".join(p.read_text(errors="ignore") for p in (d / "tests").rglob("*.py")), re.M)) if (d / "tests").is_dir() else 0
        auto = " auto_install" if man.get("auto_install") else ""
        print(f"- **{m}**{auto} ({d.parent.name}): {man.get('summary') or man.get('name')}")
        print(f"    depends in scope: {', '.join(x for x in deps if x in inscope) or '-'}; outside: {', '.join(x for x in deps if x not in inscope) or '-'}")
        if new:
            print(f"    defines: {', '.join(new)}")
        if inh:
            print(f"    extends: {', '.join(inh)}")
        print(f"    py tests: {ntest}")


def overrides(mods):
    defs = collections.defaultdict(list)
    for m in mods:
        d = module_dir(m)
        if not d:
            continue
        for p in d.rglob("*.py"):
            if {"tests", "migrations", "upgrades"} & set(p.parts):
                continue
            for i, line in enumerate(p.read_text(errors="ignore").splitlines(), 1):
                mm = re.match(r"\s+def (\w+)\(", line)
                if mm and mm.group(1) not in ("create", "write", "unlink", "default_get", "copy", "_compute_display_name"):
                    defs[mm.group(1)].append(f"{m}/{p.relative_to(d)}:{i}")
    for name, where in sorted(defs.items(), key=lambda kv: -len(kv[1])):
        mods_hit = {w.split("/")[0] for w in where}
        if len(mods_hit) > 1:
            print(f"- `{name}` ({len(mods_hit)} modules): " + ", ".join(where))


def method(name):
    for repo in roots():
        res = subprocess.run(["git", "-C", str(repo), "grep", "-n", "-E", rf"def {re.escape(name)}\(", "--", "*.py"],
                             capture_output=True, text=True)
        for line in res.stdout.splitlines():
            if "/tests/" not in line:
                print(f"{repo.name}/{line.split(':')[0]}:{line.split(':')[1]}")


def main():
    a = sys.argv[1:]
    if "--method" in a:
        method(a[a.index("--method") + 1])
        return
    names = [x for x in a if not x.startswith("--")] or list(scopes())
    mods = modules_for(names)
    (overrides if "--overrides" in a else overview)(mods)


main()
