#!/usr/bin/env python3
"""Build a class/model-aware inventory of method definitions in an Odoo module.

Walks the target module and extracts, for every Python method and every JS method
in `static/src/`, the context needed to resolve references *to the specific method*
instead of just to a name. The output is a JSON document the dead-code workflow
consumes to drive targeted reference scans and classification.

Why class/model context is the whole point:
    Three different Odoo models can each declare `action_confirm`. A grep for
    `action_confirm` tells you nothing about which of them is used. This script
    records, for every method, the class it belongs to, the Odoo `_name` /
    `_inherit` chain, decorators, visibility, and whether it looks like a
    framework-invoked hook, so the caller can later match references through
    `self.env["model"].action_confirm(...)` or `self.action_confirm(...)` or
    `super().action_confirm(...)` to the correct definition.

Usage:
    python3 build_inventory.py <module_path> [--pretty]

Output: JSON on stdout, suitable for piping into the agent's workflow.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import pathlib
import re
import sys
from dataclasses import asdict, dataclass, field
from typing import Any

# Directories we never scan — bytecode, translations, vendored libs, VCS metadata.
IGNORE_DIRS = {
    "__pycache__", ".git", "node_modules",
    "i18n", "static/lib", "static/description", "doc",
}

# Framework-invoked Python method NAMES (pure ORM / web hooks).
# Presence of one of these names on a `models.Model`-derived class means the
# framework dispatches it even if nothing in the codebase calls it by name.
FRAMEWORK_ORM_HOOKS = {
    # CRUD + copy
    "create", "write", "unlink", "copy", "copy_data", "default_get",
    # Read / search
    "read", "search", "search_read", "search_count", "search_fetch", "fetch",
    "read_group", "_read_group", "_read_group_select", "_read_group_groupby",
    "formatted_read_group",
    # Display + name
    "_compute_display_name", "name_get", "name_create", "name_search", "_name_search",
    "_search", "_rec_name_fallback",
    # Views + web
    "web_read", "web_save", "web_search_read", "web_name_search", "web_read_group",
    "fields_get", "view_init", "onchange", "get_views", "get_view", "get_formview_id",
    "get_formview_action", "load_views",
    # Lifecycle + registry + access
    "init", "_register_hook", "_auto_init", "_setup_complete",
    "check_access", "check_access_rights", "check_access_rule",
    "_check_company", "_table_query",
    # Misc dispatched helpers
    "_read_group_fields_nullify",
}

# Decorators that mark a method as framework-invoked regardless of name.
FRAMEWORK_DECORATORS = {
    "api.depends", "api.depends_context",
    "api.constrains", "api.onchange", "api.ondelete",
    "api.autovacuum", "api.model_create_multi", "api.model",
    "api.returns",
    "http.route", "route",
}

# Hook names that Odoo mixins dispatch (checked only if the model inherits the
# corresponding mixin; recorded here so downstream can gate the match).
MIXIN_HOOK_NAMES: dict[str, set[str]] = {
    "mail.thread": {
        "_track_subtype", "_track_template", "_track_filter_for_display",
        "_notify_get_action_link", "_notify_get_recipients_groups",
        "_notify_get_recipients", "_notify_by_email_add_values",
        "_message_post_after_hook", "_message_get_suggested_recipients",
        "_message_get_default_recipients", "_mail_get_partner_fields",
        "_mail_get_message_subtypes", "_mail_track",
        "_get_mail_redirect_suggested_company", "_get_customer_information",
    },
    "portal.mixin": {
        "_compute_access_url", "_get_access_action",
        "_get_report_base_filename", "_get_share_url", "_portal_ensure_token",
    },
    "rating.mixin": {
        "_rating_get_parent_field_name", "_rating_get_partner",
        "_rating_get_operator", "_rating_apply_get_default_subtype_id",
        "_rating_get_access_token",
    },
    "mail.activity.mixin": {
        "_read_progress_bar", "activity_send_mail",
    },
    "utm.mixin": {
        "_get_utm_name_field_values",
    },
}

# OWL + Odoo view-architecture lifecycle methods dispatched by the framework.
FRAMEWORK_JS_HOOKS = {
    # OWL component lifecycle
    "setup", "willStart", "willUpdateProps", "willPatch", "willUnmount",
    "willDestroy", "willRender", "mounted", "rendered", "patched",
    # Odoo view-layer lifecycle commonly subclassed
    "load", "notify", "parse", "_loadData", "exportState",
    "start", "destroy",
}


# ---------------------------------------------------------------------------
# Data shapes
# ---------------------------------------------------------------------------

@dataclass
class PythonMethod:
    name: str
    line_start: int
    line_end: int
    decorators: list[str]
    args: list[str]
    is_private: bool
    is_staticmethod: bool
    is_classmethod: bool
    is_property: bool
    overrides_super: bool  # body contains super().<name>(
    framework_hook: str | None  # 'orm' | 'route' | 'api' | 'mixin' | 'field_callback' | None


@dataclass
class PythonClass:
    file: str
    class_name: str
    line_start: int
    line_end: int
    bases: list[str]
    _name: str | None
    _inherit: list[str]
    _inherits: dict[str, str]
    is_model: bool  # bases include models.Model / TransientModel / AbstractModel
    is_controller: bool  # bases include http.Controller
    is_wizard: bool  # bases include models.TransientModel
    field_callbacks: dict[str, set[str]]  # 'compute' / 'inverse' / 'search' / ... -> {method_names}
    methods: list[PythonMethod]


@dataclass
class JsMethod:
    name: str
    line_start: int
    line_end: int
    kind: str  # 'method' | 'getter' | 'setter' | 'static_method' | 'arrow_field'
    calls_super: bool
    framework_hook: str | None  # 'owl' | 'view' | None


@dataclass
class JsClass:
    file: str
    class_name: str
    line_start: int
    line_end: int
    extends: str | None
    static_template: str | None
    static_components: list[str]
    static_props: list[str]
    methods: list[JsMethod]


@dataclass
class JsPatch:
    file: str
    target: str  # the first arg to patch(...) with .prototype stripped
    line_start: int
    line_end: int
    members: list[JsMethod]


@dataclass
class JsRegistryEntry:
    file: str
    category: str
    key: str
    value_symbol: str | None
    line: int


@dataclass
class Inventory:
    module_path: str
    module_name: str
    python_classes: list[PythonClass] = field(default_factory=list)
    python_module_functions: list[dict] = field(default_factory=list)
    js_classes: list[JsClass] = field(default_factory=list)
    js_patches: list[JsPatch] = field(default_factory=list)
    js_registry_entries: list[JsRegistryEntry] = field(default_factory=list)
    stats: dict[str, int] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Python AST walker
# ---------------------------------------------------------------------------

def _decorator_name(dec: ast.expr) -> str:
    """Flatten a decorator AST node to a dotted string (best effort)."""
    try:
        return ast.unparse(dec)
    except Exception:
        return getattr(dec, "id", "?")


def _base_name(base: ast.expr) -> str:
    try:
        return ast.unparse(base)
    except Exception:
        return "?"


def _assign_const(node: ast.Assign, target_name: str) -> Any:
    """Return the constant assigned to `target_name = ...`, or None."""
    for t in node.targets:
        if isinstance(t, ast.Name) and t.id == target_name:
            v = node.value
            if isinstance(v, ast.Constant):
                return v.value
            if isinstance(v, (ast.List, ast.Tuple)):
                out = []
                for el in v.elts:
                    if isinstance(el, ast.Constant):
                        out.append(el.value)
                return out
            if isinstance(v, ast.Dict):
                out_d: dict[str, Any] = {}
                for k, val in zip(v.keys, v.values):
                    if isinstance(k, ast.Constant) and isinstance(val, ast.Constant):
                        out_d[k.value] = val.value
                return out_d
    return None


def _body_calls_super(body: list[ast.stmt], method_name: str) -> bool:
    """True if method body contains `super().<method_name>(...)`."""
    for node in ast.walk(ast.Module(body=body, type_ignores=[])):
        if isinstance(node, ast.Call):
            fn = node.func
            if isinstance(fn, ast.Attribute) and fn.attr == method_name:
                v = fn.value
                if isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and v.func.id == "super":
                    return True
    return False


def _extract_field_callbacks(cls: ast.ClassDef) -> dict[str, set[str]]:
    """Return {'compute': {names}, 'inverse': {names}, ...} from fields on this class.

    Catches:
        name = fields.Char(compute='_compute_name', inverse='_inverse_name',
                           search='_search_name', default='_default_name',
                           selection='_selection_name', group_expand='_expand')
    """
    callbacks: dict[str, set[str]] = {
        k: set() for k in ("compute", "inverse", "search", "default",
                           "selection", "group_expand", "domain")
    }
    for item in cls.body:
        if not isinstance(item, ast.Assign):
            continue
        if not isinstance(item.value, ast.Call):
            continue
        call = item.value
        # fields.Char(...), fields.Many2one(...), etc.
        fn = call.func
        if not (isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name)
                and fn.value.id == "fields"):
            continue
        for kw in call.keywords:
            if kw.arg in callbacks and isinstance(kw.value, ast.Constant) \
                    and isinstance(kw.value.value, str):
                callbacks[kw.arg].add(kw.value.value)
    return callbacks


def _classify_py_hook(
    name: str,
    decorators: list[str],
    is_model: bool,
    model_inherits: list[str],
    field_callbacks: dict[str, set[str]],
) -> str | None:
    # Decorator-based: catches @api.depends, @http.route, etc.
    for d in decorators:
        head = d.split("(", 1)[0]
        if head in FRAMEWORK_DECORATORS:
            if head in ("http.route", "route"):
                return "route"
            if head.startswith("api."):
                return "api"
    # Named ORM/web hook on a model
    if is_model and name in FRAMEWORK_ORM_HOOKS:
        return "orm"
    # Mixin hook (only if model declares the mixin)
    for mixin in model_inherits:
        hooks = MIXIN_HOOK_NAMES.get(mixin)
        if hooks and name in hooks:
            return "mixin"
    # Field callback (name bound to fields.*(compute=/inverse=/...))
    for kind, names in field_callbacks.items():
        if name in names:
            return f"field_{kind}"
    return None


def walk_python(module_dir: pathlib.Path, inventory: Inventory) -> None:
    """Populate `inventory.python_classes` by parsing every .py in the module."""
    for root, dirs, files in os.walk(module_dir):
        dirs[:] = sorted(d for d in dirs if d not in IGNORE_DIRS and not d.startswith("."))
        # Skip tests/ during the inventory pass; they're scanned separately.
        if os.path.basename(root) == "tests":
            dirs[:] = []
            continue
        for fname in sorted(files):
            if not fname.endswith(".py"):
                continue
            py_file = pathlib.Path(root) / fname
            rel = py_file.relative_to(module_dir.parent).as_posix()
            try:
                tree = ast.parse(py_file.read_text(encoding="utf-8"),
                                 filename=str(py_file))
            except SyntaxError:
                continue
            _parse_python_file(tree, rel, inventory)


def _parse_python_file(tree: ast.Module, rel: str, inventory: Inventory) -> None:
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            _parse_class(node, rel, inventory)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            inventory.python_module_functions.append({
                "file": rel,
                "name": node.name,
                "line_start": node.lineno,
                "line_end": node.end_lineno or node.lineno,
                "decorators": [_decorator_name(d) for d in node.decorator_list],
            })


def _parse_class(cls: ast.ClassDef, rel: str, inventory: Inventory) -> None:
    bases = [_base_name(b) for b in cls.bases]
    _name = _assign_const(_find_assign(cls, "_name"), "_name") if _find_assign(cls, "_name") else None
    _inherit_raw = _assign_const(_find_assign(cls, "_inherit"), "_inherit") if _find_assign(cls, "_inherit") else None
    _inherits_raw = _assign_const(_find_assign(cls, "_inherits"), "_inherits") if _find_assign(cls, "_inherits") else None
    _inherit: list[str] = []
    if isinstance(_inherit_raw, str):
        _inherit = [_inherit_raw]
    elif isinstance(_inherit_raw, list):
        _inherit = [x for x in _inherit_raw if isinstance(x, str)]
    _inherits: dict[str, str] = _inherits_raw if isinstance(_inherits_raw, dict) else {}

    is_model = any(
        b in ("models.Model", "models.TransientModel", "models.AbstractModel")
        or b.endswith("Model") for b in bases
    )
    is_wizard = "models.TransientModel" in bases
    is_controller = any(b.endswith("Controller") or b == "http.Controller" for b in bases)

    field_callbacks = _extract_field_callbacks(cls) if is_model else {}

    methods: list[PythonMethod] = []
    for item in cls.body:
        if not isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        dec_names = [_decorator_name(d) for d in item.decorator_list]
        is_static = any(d == "staticmethod" for d in dec_names)
        is_class = any(d == "classmethod" for d in dec_names)
        is_property = any(d == "property" or d.endswith(".setter") for d in dec_names)
        line_start = item.decorator_list[0].lineno if item.decorator_list else item.lineno
        line_end = item.end_lineno or item.lineno
        fw = _classify_py_hook(item.name, dec_names, is_model, _inherit, field_callbacks)
        methods.append(PythonMethod(
            name=item.name,
            line_start=line_start,
            line_end=line_end,
            decorators=dec_names,
            args=[a.arg for a in item.args.args],
            is_private=item.name.startswith("_") and not item.name.startswith("__"),
            is_staticmethod=is_static,
            is_classmethod=is_class,
            is_property=is_property,
            overrides_super=_body_calls_super(item.body, item.name),
            framework_hook=fw,
        ))

    pc = PythonClass(
        file=rel,
        class_name=cls.name,
        line_start=cls.lineno,
        line_end=cls.end_lineno or cls.lineno,
        bases=bases,
        _name=_name if isinstance(_name, str) else None,
        _inherit=_inherit,
        _inherits=_inherits,
        is_model=is_model,
        is_controller=is_controller,
        is_wizard=is_wizard,
        field_callbacks={k: sorted(v) for k, v in field_callbacks.items() if v},
        methods=methods,
    )
    inventory.python_classes.append(pc)


def _find_assign(cls: ast.ClassDef, target_name: str) -> ast.Assign | None:
    for item in cls.body:
        if isinstance(item, ast.Assign):
            for t in item.targets:
                if isinstance(t, ast.Name) and t.id == target_name:
                    return item
    return None


# ---------------------------------------------------------------------------
# JS / OWL structural parser (regex + brace depth)
# ---------------------------------------------------------------------------

# Matches: class Foo extends Bar { ... }  or  class Foo { ... }
JS_CLASS_RE = re.compile(
    r"(?P<export>export\s+(?:default\s+)?)?\bclass(?:\s+(?P<name>(?!extends\b)[A-Za-z_$][\w$]*))?"
    r"(?:\s+extends\s+(?P<base>[A-Za-z_$][^{};]*?))?\s*{",
    re.MULTILINE,
)

# patch(Target.prototype, { ... })  or  patch(Target, { ... })
JS_PATCH_RE = re.compile(
    r"\bpatch\s*\(\s*(?P<target>[A-Za-z_$][\w$.]*?)(?:\.prototype)?\s*,\s*{",
)

# registry.category("<cat>").add("<key>", <symbol?>)
JS_REGISTRY_RE = re.compile(
    r"registry\s*\.\s*category\s*\(\s*['\"](?P<cat>[^'\"]+)['\"]\s*\)"
    r"\s*\.\s*add\s*\(\s*['\"](?P<key>[^'\"]+)['\"]\s*"
    r"(?:,\s*(?P<symbol>[A-Za-z_$][\w$.]*)\s*)?",
)

# static template = "..."     (also captures backticks)
JS_STATIC_TEMPLATE_RE = re.compile(
    r"static\s+template\s*=\s*['\"`](?P<tmpl>[^'\"`]+)['\"`]",
)

# static components = { A, B, C }
JS_STATIC_COMPONENTS_RE = re.compile(
    r"static\s+components\s*=\s*{(?P<body>[^}]*)}",
    re.DOTALL,
)

# static props = ["a", "b"]  or  static props = { a: {}, b: {} }
JS_STATIC_PROPS_LIST_RE = re.compile(
    r"static\s+props\s*=\s*\[(?P<body>[^\]]*)\]",
    re.DOTALL,
)
JS_STATIC_PROPS_OBJ_RE = re.compile(
    r"static\s+props\s*=\s*{(?P<body>[^}]*)}",
    re.DOTALL,
)

# Method shapes found inside a class / patch body (brace-depth 1 relative to it).
# Order matters: match the most specific forms first.
_JS_NAME = r"#?(?P<name>[A-Za-z_$][\w$]*)"
_JS_PARAMS = r"\((?:[^()]|\([^()]*\))*\)"  # with one level of brackets inside, as in `(done = () => {})`
JS_METHOD_PATTERNS = [
    ("getter", re.compile(rf"^\s*(?:static\s+)?get\s+{_JS_NAME}\s*\(\s*\)\s*{{")),
    ("setter", re.compile(rf"^\s*(?:static\s+)?set\s+{_JS_NAME}\s*{_JS_PARAMS}\s*{{")),
    ("static_method", re.compile(rf"^\s*static\s+(?:async\s+)?\*?\s*{_JS_NAME}\s*{_JS_PARAMS}\s*{{")),
    ("method", re.compile(rf"^\s*(?:async\s+)?\*?\s*{_JS_NAME}\s*{_JS_PARAMS}\s*{{")),
    ("arrow_field", re.compile(rf"^\s*(?:static\s+)?{_JS_NAME}\s*=\s*(?:async\s*)?(?:{_JS_PARAMS}|[A-Za-z_$][\w$]*)\s*=>")),
]

# Keywords that look like a method head but aren't.
JS_METHOD_BLACKLIST = {"if", "for", "while", "switch", "catch", "else", "do", "return", "function"}


def _skip_literal(src: str, i: int) -> int:
    """The index after the string, template, regex or comment that starts at i, or i when none does."""
    c, n = src[i], len(src)
    if src.startswith("//", i):
        nl = src.find("\n", i)
        return n if nl == -1 else nl
    if src.startswith("/*", i):
        end = src.find("*/", i + 2)
        return n if end == -1 else end + 2
    if c in "'\"`":
        j = i + 1
        while j < n and src[j] != c:
            if c == "`" and src.startswith("${", j):
                end = _find_matching_brace(src, j + 1)
                j = n if end == -1 else end + 1
            elif c != "`" and src[j] == "\n":
                return i + 1  # no string after all, an apostrophe in a regex or in JSX
            else:
                j += 2 if src[j] == "\\" else 1
        return j + 1
    if c == "/" and re.search(r"(^|[(,=:\[!&|?{};+\n]|\breturn|=>)\s*$", src[max(0, i - 40):i]):
        m = re.compile(r"/(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\[\n])+/[a-z]*").match(src, i)
        return m.end() if m else i + 1
    return i


def _find_matching_brace(src: str, open_pos: int) -> int:
    """Return the index of the `}` that matches the `{` at `open_pos`, or -1.

    Skips braces inside strings, templates, regexes and comments.
    """
    depth = 0
    i = open_pos
    while i < len(src):
        after = _skip_literal(src, i)
        if after != i:
            i = after
            continue
        if src[i] == "{":
            depth += 1
        elif src[i] == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def _end_of_statement(src: str, i: int, end: int) -> int:
    """The index after the class field, expression or unknown member at i: a `;`, a `,` or a line end
    outside brackets, but not a line end before a line that goes on with `.`, `?`, `:`, `&&`, `||`..."""
    depth = 0
    while i < end:
        after = _skip_literal(src, i)
        if after != i:
            i = after
            continue
        c = src[i]
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif depth <= 0 and (c in ";," or c == "\n" and not re.match(r"\s*([.?:+*/%]|&&|\|\||=>)", src[i:i + 200])
                             and not re.search(r"(=>?|[(,?:+&|])\s*$", src[max(0, i - 40):i])):
            return i + 1
        i += 1
    return end


def _line_of(src: str, pos: int) -> int:
    return src.count("\n", 0, pos) + 1


def _parse_members(body: str, body_offset: int, src: str) -> list[JsMethod]:
    """Extract methods, getters and arrow functions from a class or patch body.

    Goes from member to member and jumps over each one's own body, so that what is inside a method
    is never taken for a member. Catches the common patterns without a full JS parser.
    """
    members: list[JsMethod] = []
    i, end = body_offset, body_offset + len(body)
    while i < end:
        if src[i].isspace() or src[i] in ";,":
            i += 1
            continue
        if src.startswith(("//", "/*"), i):
            i = _skip_literal(src, i)
            continue
        head = src[i:min(end, i + 2000)]
        for kind, pat in JS_METHOD_PATTERNS:
            m = pat.match(head)
            if m and m.group("name") not in JS_METHOD_BLACKLIST:
                break
        else:
            i = max(i + 1, _end_of_statement(src, i, end))
            continue
        name, start = m.group("name"), i
        if kind == "arrow_field":
            after = i + m.end()
            while after < end and src[after].isspace():
                after += 1
            brace = after if src.startswith("{", after) else -1
            close = _find_matching_brace(src, brace) if brace != -1 else _end_of_statement(src, after, end) - 1
        else:
            brace = i + m.end() - 1
            close = _find_matching_brace(src, brace)
        if close == -1 or close >= end:  # not understood: go on with the next line
            nl = src.find("\n", i)
            i = end if nl == -1 else nl + 1
            continue
        members.append(JsMethod(
            name=name,
            line_start=_line_of(src, start),
            line_end=_line_of(src, close),
            kind=kind,
            calls_super=re.search(rf"\bsuper\s*\.\s*{re.escape(name)}\s*\(", src[start:close]) is not None,
            framework_hook=_classify_js_hook(name),
        ))
        i = close + 1
    return members


def _classify_js_hook(name: str) -> str | None:
    if name in FRAMEWORK_JS_HOOKS:
        if name in {"setup", "willStart", "willUpdateProps", "willPatch",
                    "willUnmount", "willDestroy", "willRender",
                    "mounted", "rendered", "patched"}:
            return "owl"
        return "view"
    return None


def walk_javascript(module_dir: pathlib.Path, inventory: Inventory) -> None:
    static_src = module_dir / "static" / "src"
    if not static_src.is_dir():
        return
    for root, dirs, files in os.walk(static_src):
        dirs[:] = sorted(d for d in dirs
                         if d not in {"lib", "description", "tests"}
                         and not d.startswith("."))
        for fname in sorted(files):
            if not fname.endswith(".js"):
                continue
            js_file = pathlib.Path(root) / fname
            rel = js_file.relative_to(module_dir.parent).as_posix()
            src = js_file.read_text(encoding="utf-8", errors="replace")
            _parse_js_file(src, rel, inventory)


def _parse_js_file(src: str, rel: str, inventory: Inventory) -> None:
    # Classes
    for m in JS_CLASS_RE.finditer(src):
        open_brace = src.find("{", m.end() - 1)
        if open_brace == -1:
            continue
        close = _find_matching_brace(src, open_brace)
        if close == -1:
            continue
        body = src[open_brace + 1: close]
        members = _parse_members(body, open_brace + 1, src)
        # Separate getters/setters from methods only in `kind`; keep together.
        tmpl_m = JS_STATIC_TEMPLATE_RE.search(body)
        comp_m = JS_STATIC_COMPONENTS_RE.search(body)
        static_components: list[str] = []
        if comp_m:
            for part in comp_m.group("body").split(","):
                p = part.strip()
                if p and not p.startswith("//"):
                    static_components.append(p.split(":", 1)[0].strip())
        props_m = JS_STATIC_PROPS_LIST_RE.search(body) or JS_STATIC_PROPS_OBJ_RE.search(body)
        static_props: list[str] = []
        if props_m:
            for part in re.split(r"[,\n]", props_m.group("body")):
                p = part.strip().strip('"\'')
                if not p or p.startswith("//") or p.startswith("*"):
                    continue
                static_props.append(p.split(":", 1)[0].strip().strip('"\''))
        inventory.js_classes.append(JsClass(
            file=rel,
            class_name=m.group("name") or "(unnamed)",
            line_start=_line_of(src, m.start()),
            line_end=_line_of(src, close),
            extends=(m.group("base") or "").strip() or None,
            static_template=tmpl_m.group("tmpl") if tmpl_m else None,
            static_components=static_components,
            static_props=static_props,
            methods=members,
        ))

    # patch() blocks
    for m in JS_PATCH_RE.finditer(src):
        open_brace = src.find("{", m.end() - 1)
        if open_brace == -1:
            continue
        close = _find_matching_brace(src, open_brace)
        if close == -1:
            continue
        body = src[open_brace + 1: close]
        # Inside patch({ ... }) the entries are `name(...) { ... }` or
        # `name: function(...) { ... }` or `name: (...) => ...`.
        # Reuse the member parser; it covers most shapes.
        members = _parse_members(body, open_brace + 1, src)
        inventory.js_patches.append(JsPatch(
            file=rel,
            target=m.group("target"),
            line_start=_line_of(src, m.start()),
            line_end=_line_of(src, close),
            members=members,
        ))

    # registry.category("...").add("...", ...)
    for m in JS_REGISTRY_RE.finditer(src):
        inventory.js_registry_entries.append(JsRegistryEntry(
            file=rel,
            category=m.group("cat"),
            key=m.group("key"),
            value_symbol=(m.group("symbol") or None),
            line=_line_of(src, m.start()),
        ))


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------

def _candidates_view(inv: Inventory) -> dict:
    """Compact view: only methods/members that aren't already framework-invoked.

    These are the targets the reference-scan pass needs to check. Everything with
    a `framework_hook` is dispatched by Odoo and should be skipped.
    """
    py = []
    for c in inv.python_classes:
        unclassed = [
            {"name": m.name, "line_start": m.line_start, "line_end": m.line_end,
             "is_private": m.is_private, "overrides_super": m.overrides_super,
             "decorators": m.decorators}
            for m in c.methods if m.framework_hook is None
        ]
        if not unclassed:
            continue
        py.append({
            "file": c.file, "class_name": c.class_name,
            "_name": c._name, "_inherit": c._inherit,
            "is_model": c.is_model, "is_controller": c.is_controller,
            "is_wizard": c.is_wizard,
            "field_callbacks": c.field_callbacks,
            "methods": unclassed,
        })
    js_cls = []
    for c in inv.js_classes:
        unclassed = [
            {"name": m.name, "line_start": m.line_start, "line_end": m.line_end,
             "kind": m.kind, "calls_super": m.calls_super}
            for m in c.methods if m.framework_hook is None
        ]
        if not unclassed:
            continue
        js_cls.append({
            "file": c.file, "class_name": c.class_name, "extends": c.extends,
            "static_template": c.static_template,
            "static_components": c.static_components,
            "methods": unclassed,
        })
    js_patches = []
    for p in inv.js_patches:
        unclassed = [
            {"name": m.name, "line_start": m.line_start, "line_end": m.line_end,
             "kind": m.kind, "calls_super": m.calls_super}
            for m in p.members if m.framework_hook is None
        ]
        if not unclassed:
            continue
        js_patches.append({
            "file": p.file, "target": p.target,
            "line_start": p.line_start, "line_end": p.line_end,
            "members": unclassed,
        })
    # Routes are framework-dispatched, but a route that declares its own URL is
    # only alive if something links to that URL. `@route()` with no path
    # inherits the parent's URL (an override) and is not listed.
    routes = []
    for c in inv.python_classes:
        for m in c.methods:
            if m.framework_hook != "route":
                continue
            paths = sorted({p for d in m.decorators
                            for p in re.findall(r"['\"](/[^'\"]*)['\"]", d)})
            if paths:
                routes.append({
                    "file": c.file, "class_name": c.class_name, "name": m.name,
                    "line_start": m.line_start, "line_end": m.line_end,
                    "paths": paths,
                })
    return {
        "module_name": inv.module_name,
        "stats": inv.stats,
        "python_candidates": py,
        "route_candidates": routes,
        "js_class_candidates": js_cls,
        "js_patch_candidates": js_patches,
        "js_registry_entries": [asdict(e) for e in inv.js_registry_entries],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("module_path", help="Path to the Odoo module directory")
    ap.add_argument("--pretty", action="store_true", help="Indent JSON output")
    ap.add_argument(
        "--candidates-only", action="store_true",
        help=("Emit only methods without an assigned framework_hook, grouped by "
              "containing class / patch. Use this to feed the reference-scan pass."),
    )
    args = ap.parse_args()

    module_dir = pathlib.Path(args.module_path).resolve()
    if not module_dir.is_dir():
        print(f"error: {module_dir} is not a directory", file=sys.stderr)
        return 2

    inventory = Inventory(
        module_path=str(module_dir),
        module_name=module_dir.name,
    )
    walk_python(module_dir, inventory)
    walk_javascript(module_dir, inventory)

    inventory.stats = {
        "python_classes": len(inventory.python_classes),
        "python_methods": sum(len(c.methods) for c in inventory.python_classes),
        "python_module_functions": len(inventory.python_module_functions),
        "js_classes": len(inventory.js_classes),
        "js_methods": sum(len(c.methods) for c in inventory.js_classes),
        "js_patches": len(inventory.js_patches),
        "js_patch_members": sum(len(p.members) for p in inventory.js_patches),
        "js_registry_entries": len(inventory.js_registry_entries),
    }

    data = _candidates_view(inventory) if args.candidates_only else asdict(inventory)
    sys.stdout.write(json.dumps(data, indent=2 if args.pretty else None))
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
