#!/usr/bin/env python3
"""
Heuristic scanner for Owl 2 -> Owl 3 (Odoo 20.0) migration candidates.

It only lists candidates with file:line anchors. Every hit must be read in
context before it goes into a spec (a getter may not be reactive UI state,
a registry .add() is only a smell when it runs inside a service start()).

Usage:
    python3 scan_owl2_migration.py /path/to/odoo_addon/static/src
    python3 scan_owl2_migration.py /path/to/odoo_addon --output spec_draft.md
"""

import argparse
import os
import re
from collections import defaultdict
from pathlib import Path

S_SERVICES = "1. Services & Registry Side-Effects"
S_STATE = "2. Component State (`proxy` / `useState` → `signal` & `computed`)"
S_LIFECYCLE = "3. Lifecycle Hooks (`onPatched` rules §3.1 & Removed Hooks)"
S_PROPS = "4. Props, DOM Refs (`signal.ref`), and QWeb Templates"

SKIP_DIRS = {"node_modules", ".git", "__pycache__", "lib"}


LIFECYCLE = {
    "onWillUpdateProps": "`onWillUpdateProps` still works in Owl 3 → if it only derives a value: `useProps` + `computed`/`asyncComputed`/`useEffect`.",
    "onWillRender": "`onWillRender` is only left in `@web/owl2/utils` → `computed`.",
    "onRendered": "`onRendered` is removed → `onMounted`/`onPatched`, or `useEffect`.",
    "status": "`status()` is removed → `Scope.isDestroyed()`.",
}


def _arguments(text: str, start: int) -> str:
    """The text between the bracket at start and the one that closes it."""
    depth = 0
    for i in range(start, len(text)):
        depth += (text[i] in "([{") - (text[i] in ")]}")
        if not depth:
            return text[start + 1:i]
    return text[start + 1:]


def _state(match) -> str:
    return _analyze_state_object(match[1], _arguments(match.string, match.end() - 1))


def _effect_with_dependencies(match) -> str | None:
    if re.search(r",\s*\(\s*\)\s*=>\s*\[[^\[]*\]\s*,?\s*$", _arguments(match.string, match.end() - 1)):
        return "Owl 2 `useEffect` dependency array → drop the second argument; Owl 3 tracks signals read in the body."
    return None


def _analyze_state_object(func_name: str, body: str) -> str:
    body = re.sub(r"//.*", "", body)
    flat = body
    while (inner := re.sub(r"\([^()\[\]{}]*\)|\[[^()\[\]{}]*\]|\{[^()\[\]{}]*\}", "", flat)) != flat:
        flat = inner  # only the commas between the keys of the object itself count
    keys = [k.split(":")[0].strip() for k in flat.split(",") if k.strip()]
    body = " ".join(body.split()).rstrip(",")
    if len(keys) == 1:
        return f"single-key `{func_name}({{{body.strip()}}})` → `signal(...)` (or `computed` if derived)."
    if len(keys) == 2:
        return f"two-key `{func_name}` (`{keys[0]}`, `{keys[1]}`) → two `signal()` fields (or `computed` if derived)."
    return f"`{func_name}` with {len(keys)} keys → evaluate splitting independent primitives into `signal()` and derived keys into `computed()`."


JS_RULES = [
    (
        S_SERVICES,
        re.compile(r"""registry\.category\(\s*['"]services['"]\s*\)\.add\(\s*['"]([^'"]+)['"]"""),
        lambda m: f"Service `{m.group(1)}` registration → evaluate converting into an Owl 3 `Plugin` (`extends Plugin`).",
    ),
    (
        S_SERVICES,
        re.compile(r"""registry\.category\(\s*['"](formatters|parsers|fields|views)['"]\s*\)\.add\("""),
        lambda m: f"`{m.group(1)}` registry mutation → if inside a service `start()`, extract into a standalone module-level registration.",
    ),
    (
        S_STATE,
        re.compile(r"""\b(useState|proxy)\(\s*\{"""),
        _state,
    ),
    (
        S_STATE,
        re.compile(r"""^[ \t]*get\s+([A-Za-z0-9_]+)\s*\(\s*\)\s*\{""", re.MULTILINE),
        lambda m: f"`{m.group(1)}` getter → consider cached `computed(() => ...)` if it derives reactive UI state.",
    ),
    (
        S_LIFECYCLE,
        re.compile(r"""\bonPatched\s*\("""),
        lambda _: "`onPatched` → Owl 3 narrowed it (rules §3.1) to the component's own DOM repaints. If used to detect `resId`/prop/state changes, replace with `useEffect`.",
    ),
    (
        S_LIFECYCLE,
        # (?<![\w.]) avoids matching obj.status( or fooStatus(
        re.compile(r"""(?<![\w.])(onWillUpdateProps|onWillRender|onRendered|status)\s*\("""),
        lambda m: LIFECYCLE[m.group(1)],
    ),
    (
        S_LIFECYCLE,
        re.compile(r"""\buseEffect\s*\("""),
        _effect_with_dependencies,
    ),
    (
        S_PROPS,
        re.compile(r"""\buseRef\s*\(\s*['"]([^'"]+)['"]\s*\)"""),
        lambda m: f"`useRef(\"{m.group(1)}\")` → `{m.group(1)}Ref = signal.ref()`, bind with `t-ref=\"this.{m.group(1)}Ref\"`.",
    ),
    (
        S_PROPS,
        re.compile(r"""\bstatic\s+(props|defaultProps)\s*="""),
        lambda m: f"`static {m.group(1)}` → `props = useProps({{ ... }})` using `types as t`.",
    ),
]

XML_RULES = [
    (
        S_PROPS,
        re.compile(r"""\bt-esc="""),
        lambda _: "`t-esc` → `t-out`, and prefix component properties with `this.`.",
    ),
    (
        S_PROPS,
        re.compile(r"""\bt-slot="""),
        lambda _: "`t-slot` → `t-call-slot`.",
    ),
    (
        S_PROPS,
        re.compile(r"""\bt-ref=['"](?!this\.)([^'"]+)['"]"""),
        lambda m: f"`t-ref=\"{m.group(1)}\"` → signal ref `t-ref=\"this.{m.group(1)}Ref\"`.",
    ),
]


def scan_file(fpath: Path, rel_path: Path, rules, results) -> None:
    # The whole text, not line by line: a call is often written over several lines.
    text = fpath.read_text(encoding="utf-8", errors="ignore")
    for scope, regex, formatter in rules:
        hits = {}
        for match in regex.finditer(text):
            advice = formatter(match)
            if advice:
                hits.setdefault(text.count("\n", 0, match.start()) + 1, advice)
        results[scope] += [f"- `{rel_path}:{line}` — {advice}" for line, advice in hits.items()]


def scan_module(root_path: Path) -> dict:
    results = defaultdict(list)
    for dirpath, dirnames, filenames in os.walk(root_path):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fname in sorted(filenames):
            fpath = Path(dirpath) / fname
            rel_path = fpath.relative_to(root_path)
            if fname.endswith((".js", ".ts")):
                scan_file(fpath, rel_path, JS_RULES, results)
            elif fname.endswith(".xml"):
                scan_file(fpath, rel_path, XML_RULES, results)
    return results


def format_markdown_report(module_name: str, results: dict) -> str:
    out = [
        f"# Specification: OWL 3 Conversion Audit for `{module_name}`\n",
        "> Check if the points below are still valid because the framework JS team "
        f"also actively works on OWL 3 conversion. If you find other things to do in the components inside `{module_name}`, "
        "don't hesitate to add some points in this task so we know what we have done in this task.\n",
        "> Draft produced by a regex scanner: verify each hit in context before keeping it.\n",
    ]
    if not any(results.values()):
        out.append("No legacy Owl 2 or transitional proxy patterns detected.")
        return "\n".join(out)

    for scope in sorted(scope for scope, hits in results.items() if hits):
        out.append(f"## {scope}")
        out.extend(results[scope])
        out.append("")
    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser(description="Scan an Odoo module for Owl 2 -> Owl 3 migration candidates.")
    parser.add_argument("path", help="Path to the Odoo addon or its static/src directory")
    parser.add_argument("--output", "-o", help="Optional output markdown file path")
    args = parser.parse_args()

    target = Path(args.path).resolve()
    if not target.exists():
        raise SystemExit(f"Error: path '{target}' does not exist.")

    report = format_markdown_report(target.name, scan_module(target))
    if args.output:
        Path(args.output).write_text(report, encoding="utf-8")
        print(f"Saved migration specification draft to {args.output}")
    else:
        print(report)


if __name__ == "__main__":
    main()
