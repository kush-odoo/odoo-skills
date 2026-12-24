#!/usr/bin/env python3
"""Shortlist methods that have no production reference.

Runs the inventory on one or more modules, then counts name-level references
with ripgrep, split into production and test code. It prints only the methods
that need attention, so the caller never reads raw grep output.

A definition is not a reference, and neither is a `super().name(` /
`super.name(` call: an override chain that nothing calls is dead even though
every link in it "references" the name.

Tiers printed (JSON):
  no_reference   no production reference anywhere in the search roots.
                 `tests` lists the test call sites; non-empty means Test-Only.
  outside_only   production references exist, but none inside the audited
                 modules, and the definition does not look like an override.
                 The hits may belong to a same-named method on an unrelated
                 class/model. Each one needs class/model resolution.
  likely_overridden
                 same situation, but the definition calls super, sits in a
                 patch, or its JS class extends another class, so the outside
                 hits are probably the base class calling it. Names only;
                 spot-check any that look suspicious.
  routes         routes that declare their own URL, for a link check.
  registry       registry entries, for a consumer check.

Everything not printed has a name-level production reference inside the
audited modules. That is evidence of use, not proof: a same-named method on
another class in the same family can still mask a dead one.

Usage:
  count_references.py <module_dir> [<module_dir> ...] --roots <dir> [<dir> ...]
                      [--with-dependents]

--with-dependents adds every module under the roots whose manifest depends,
directly or transitively, on one of the given modules.
"""
from __future__ import annotations

import argparse
import ast
import collections
import json
import pathlib
import re
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
GLOBS = ["-g", "*.py", "-g", "*.js", "-g", "*.xml",
         "-g", "!**/__pycache__/**", "-g", "!**/i18n/**",
         "-g", "!**/static/lib/**", "-g", "!**/static/description/**",
         "-g", "!**/doc/**"]
TOKEN = re.compile(r"[A-Za-z_$][\w$]*")
JS_DEF_PRE = re.compile(r"^\s*(async\s+|get\s+|set\s+|static\s+)*[*#]?$")
JS_DEF_POST = re.compile(r"\((?:[^()]|\([^()]*\))*\)\s*\{|=\s*(async\s*)?(\([^)]*\)|\w+)\s*=>")
SUPER_PRE = re.compile(r"super(\(\))?\.\s*$")
COMMENT = ("#", "//", "<!--", "/*")


def find_dependents(modules: list[pathlib.Path], roots: list[pathlib.Path]) -> list[pathlib.Path]:
    deps: dict[str, tuple[set[str], pathlib.Path]] = {}
    for root in roots:
        for mf in root.rglob("__manifest__.py"):
            try:
                data = ast.literal_eval(mf.read_text(encoding="utf-8"))
            except (SyntaxError, ValueError):
                continue
            deps[mf.parent.name] = (set(data.get("depends", [])), mf.parent)
    family = {m.name for m in modules}
    changed = True
    while changed:
        changed = False
        for name, (d, _) in deps.items():
            if name not in family and d & family:
                family.add(name)
                changed = True
    known = {m.name: m for m in modules}
    return [known.get(n) or deps[n][1] for n in sorted(family)]


def inventory(module: pathlib.Path) -> dict:
    out = subprocess.run(
        [sys.executable, str(HERE / "build_inventory.py"), str(module), "--candidates-only"],
        capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def scan(names: set[str], paths: list[pathlib.Path]):
    """Return ({name: prod_count}, {name: [test file:line]}) for the paths."""
    prod: collections.Counter = collections.Counter()
    tests: dict[str, list[str]] = collections.defaultdict(list)
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as fh:
        fh.write("\n".join(sorted(names)))
    out = subprocess.run(
        ["rg", "-w", "-F", "-f", fh.name, "-n", "--no-heading", *GLOBS, *map(str, paths)],
        capture_output=True, text=True)
    pathlib.Path(fh.name).unlink()
    if out.returncode > 1:  # 1 only means that nothing was found
        sys.exit(f"rg failed, so the counts would be wrong: {out.stderr.strip()[:500]}")
    for line in out.stdout.splitlines():
        m = re.match(r"(.+?):(\d+):(.*)", line)
        if not m:
            continue
        f, ln, txt = m.groups()
        if txt.lstrip().startswith(COMMENT):
            continue
        is_test = "/tests/" in f
        for t in TOKEN.finditer(txt):
            n = t.group()
            if n not in names:
                continue
            pre, post = txt[:t.start()], txt[t.end():].lstrip()
            if pre.rstrip().endswith("def") or SUPER_PRE.search(pre):
                continue
            if f.endswith(".js") and JS_DEF_PRE.match(pre) and JS_DEF_POST.match(post):
                continue
            if is_test:
                tests[n].append(f"{f}:{ln}")
            else:
                prod[n] += 1
    return prod, tests


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("modules", nargs="+")
    ap.add_argument("--roots", nargs="+", required=True,
                    help="Addon directories to search for references")
    ap.add_argument("--with-dependents", action="store_true")
    args = ap.parse_args()

    modules = [pathlib.Path(m).resolve() for m in args.modules]
    roots = [pathlib.Path(r).resolve() for r in args.roots]
    if missing := [str(p) for p in modules + roots if not p.is_dir()]:
        sys.exit(f"no such folder: {', '.join(missing)}")
    if args.with_dependents:
        modules = find_dependents(modules, roots)

    defs: dict[str, list[dict]] = collections.defaultdict(list)
    routes, registry = [], []
    for mod in modules:
        inv = inventory(mod)
        for c in inv["python_candidates"]:
            owner = c["_name"] or ",".join(c["_inherit"]) or None
            for m in c["methods"]:
                defs[m["name"]].append({
                    "where": f'{c["file"]}#L{m["line_start"]}-L{m["line_end"]}',
                    "class": c["class_name"], "model": owner,
                    "public": not m["is_private"], "calls_super": m["overrides_super"]})
        for c in inv["js_class_candidates"]:
            for m in c["methods"]:
                defs[m["name"]].append({
                    "where": f'{c["file"]}#L{m["line_start"]}-L{m["line_end"]}',
                    "class": c["class_name"], "extends": c["extends"],
                    "kind": m["kind"], "calls_super": m["calls_super"]})
        for p in inv["js_patch_candidates"]:
            for m in p["members"]:
                defs[m["name"]].append({
                    "where": f'{p["file"]}#L{m["line_start"]}-L{m["line_end"]}',
                    "patch": p["target"], "kind": m["kind"],
                    "calls_super": m["calls_super"]})
        routes += inv["route_candidates"]
        registry += inv["js_registry_entries"]

    names = set(defs)
    all_prod, all_tests = scan(names, roots)
    fam_prod, _ = scan(names, modules)

    def is_override(d: dict) -> bool:
        return bool(d.get("calls_super") or d.get("patch") or d.get("extends"))

    no_ref, outside, overridden = [], [], []
    for n in sorted(names):
        if all_prod[n] == 0:
            no_ref.append({"name": n, "definitions": defs[n], "tests": all_tests.get(n, [])})
        elif fam_prod[n] == 0:
            plain = [d for d in defs[n] if not is_override(d)]
            if plain:
                outside.append({"name": n, "definitions": plain,
                                "outside_refs": all_prod[n], "tests": all_tests.get(n, [])})
            else:
                overridden.append(n)

    json.dump({
        "modules": [m.name for m in modules],
        "candidate_names": len(names),
        "no_reference": no_ref,
        "outside_only": outside,
        "likely_overridden": overridden,
        "routes": routes,
        "registry": [f'{e["category"]}:{e["key"]} ({e["file"]}:{e["line"]})' for e in registry],
    }, sys.stdout)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
