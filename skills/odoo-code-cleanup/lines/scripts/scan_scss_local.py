#!/usr/bin/env python3
"""Obsolete-code scan for Odoo SCSS/CSS files. Stdlib only.

Usage:
    scan_scss_local.py <path-or-module> [--roots DIR ...] [--include-tests]

<path-or-module>: a file, a directory or an addon name (resolved under --roots, the
cwd or ./addons). Without --roots only the local (T0) categories run. With --roots
(addons directories, e.g. odoo/addons enterprise) the repo-wide candidates run too.

Prints a JSON list of findings {id, file, line, element, snippet, confidence, note}
plus category specific keys (report_bundle, dynamic_suspect, ...).

Local IDs   : CSS-09 duplicate declaration  CSS-10 duplicate selector/rule  CSS-11 empty rule
              CSS-12 obsolete vendor prefix  CSS-14 constant @if  CSS-15 commented-out code
              CSS-16 removal marker
Repo-wide   : CSS-01 class with no emitter  CSS-06 style file in no bundle  CSS-03 unused $variable  CSS-05 unused mixin/function
              CSS-07/CSS-08 custom property never read (CSS-08 = in a *.dark.* file)
Candidates only: read references/categories_scss.md (Verify / false positives) first.
.css files are not compiled by Sass in Odoo: only /* */ comments exist there.
"""
import argparse
import ast
import collections
import glob
import json
import os
import re
import sys

SKIP_DIRS = {"i18n", "__pycache__", "node_modules", "doc", "docs", ".git", "lib", "migrations"}
TEST_DIRS = {"tests", "test"}
STYLE_EXT = (".scss", ".css", ".sass")


# --------------------------------------------------------------------------- tokenizer
def skip_interp(src, i):
    """src[i:i+2] == '#{'. Return the index of the matching '}' (strings and nesting aware)."""
    n, depth, j = len(src), 0, i + 1
    while j < n:
        ch = src[j]
        if ch in "\"'":
            q = ch
            j += 1
            while j < n and src[j] != q:
                if src[j] == "\\":
                    j += 1
                j += 1
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return j
        j += 1
    return n - 1


def lex(src, scss=True):
    """Strip comments (keeping newlines). Return (stripped, comments).
    comments = [(first_line, last_line, text, 'block'|'line')]. Strings, url(...) and #{...} are opaque."""
    out, comments = [], []
    i, n, line = 0, len(src), 1
    while i < n:
        c = src[i]
        if c in "\"'":
            j = i + 1
            while j < n and src[j] != c:
                if src[j] == "\\":
                    j += 1
                j += 1
            seg = src[i:j + 1]
            out.append(seg)
            line += seg.count("\n")
            i = j + 1
        elif src.startswith("/*", i):
            j = src.find("*/", i + 2)
            j = n if j < 0 else j + 2
            seg = src[i:j]
            comments.append((line, line + seg.count("\n"), seg[2:-2] if seg.endswith("*/") else seg[2:], "block"))
            out.append("\n" * seg.count("\n"))
            line += seg.count("\n")
            i = j
        elif scss and src.startswith("//", i):
            j = src.find("\n", i)
            j = n if j < 0 else j
            comments.append((line, line, src[i + 2:j], "line"))
            i = j
        elif src[i:i + 4].lower() == "url(" and i + 4 < n and src[i + 4] not in "\"'":
            j = src.find(")", i)
            j = n if j < 0 else j + 1
            out.append(src[i:j])
            line += src[i:j].count("\n")
            i = j
        elif src.startswith("#{", i):
            j = skip_interp(src, i)
            seg = src[i:j + 1]
            out.append(seg)
            line += seg.count("\n")
            i = j + 1
        else:
            if c == "\n":
                line += 1
            out.append(c)
            i += 1
    return "".join(out), comments


class Block:
    __slots__ = ("sel", "line", "end", "parent", "decls", "kids", "res")

    def __init__(self, sel, line, parent):
        self.sel, self.line, self.end, self.parent = sel, line, line, parent
        self.decls, self.kids, self.res = [], [], None

    @property
    def is_at(self):
        return self.sel.startswith("@")

    def ancestors(self):
        p = self.parent
        while p is not None:
            yield p
            p = p.parent


def parse_tree(stripped):
    """Brace aware parse of comment-free text into a Block tree. decls = [(text, line)]."""
    root = Block("", 1, None)
    cur = root
    buf, start, line, paren = [], 1, 1, 0
    i, n = 0, len(stripped)

    def add(ch):
        nonlocal start
        if not buf:
            start = line
        buf.append(ch)

    while i < n:
        c = stripped[i]
        if c == "\n":
            line += 1
        if c in "\"'":
            j = i + 1
            while j < n and stripped[j] != c:
                if stripped[j] == "\\":
                    j += 1
                j += 1
            seg = stripped[i:j + 1]
            add(seg)
            line += seg.count("\n")
            i = j + 1
            continue
        if stripped.startswith("#{", i):
            j = skip_interp(stripped, i)
            seg = stripped[i:j + 1]
            add(seg)
            line += seg.count("\n")
            i = j + 1
            continue
        if c == "(":
            paren += 1
        elif c == ")":
            paren -= 1
        if c == "{" and paren <= 0:
            sel = "".join(buf).strip()
            b = Block(sel, start, cur)
            cur.kids.append(b)
            cur = b
            buf = []
        elif c == "}" and paren <= 0:
            t = "".join(buf).strip()
            if t:
                cur.decls.append((t, start))
            cur.end = line
            if cur.parent is not None:
                cur = cur.parent
            buf = []
        elif c == ";" and paren <= 0:
            t = "".join(buf).strip()
            if t:
                cur.decls.append((t, start))
            buf = []
        elif buf or c not in " \t\r\n":
            add(c)
        i += 1
    return root


def walk(b):
    for k in b.kids:
        yield k
        yield from walk(k)


def split_sel(t):
    parts, depth, cur = [], 0, []
    for ch in t:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur).strip())
    return [p for p in parts if p]


def resolve(b):
    """Fill b.res with fully resolved selector strings (at-rules are transparent)."""
    for k in b.kids:
        par = b.res if b.res is not None else [""]
        if k.is_at or k.sel.endswith(":") or k.sel.startswith("%"):
            k.res = par
        else:
            k.res = [(c.replace("&", p) if "&" in c else (p + " " + c).strip()) for p in par for c in split_sel(k.sel)]
        resolve(k)


def in_kind(b, kinds):
    return any(a.sel.startswith(kinds) for a in [b] + list(b.ancestors()))


# --------------------------------------------------------------------------- file discovery / bundles
def skip_dir_parts(path, include_tests):
    parts = path.split(os.sep)
    if any(p in SKIP_DIRS for p in parts):
        return True
    j = "/" + "/".join(parts) + "/"
    if "/static/description/" in j:
        return True
    if not include_tests and any(p in TEST_DIRS for p in parts):
        return True
    return False


def resolve_target(target, roots):
    if os.path.exists(target):
        return os.path.abspath(target)
    for r in list(roots) + [os.getcwd(), os.path.join(os.getcwd(), "addons")]:
        p = os.path.join(r, target)
        if os.path.isdir(p):
            return os.path.abspath(p)
    return None


def iter_styles(target, include_tests):
    if os.path.isfile(target):
        yield target
        return
    for dp, dn, fn in os.walk(target):
        dn[:] = sorted(d for d in dn if not skip_dir_parts(os.path.join(dp, d), include_tests))
        for f in sorted(fn):
            if f.endswith(STYLE_EXT) and ".min." not in f:
                yield os.path.join(dp, f)


def module_dir(path):
    d = os.path.dirname(os.path.abspath(path)) if os.path.isfile(path) else os.path.abspath(path)
    while d != os.path.dirname(d):
        if os.path.exists(os.path.join(d, "__manifest__.py")):
            return d
        d = os.path.dirname(d)
    return None


def load_manifest(mdir):
    try:
        tree = ast.parse(open(os.path.join(mdir, "__manifest__.py"), encoding="utf-8").read())
        for node in tree.body:
            val = getattr(node, "value", None)
            if isinstance(val, ast.Dict):
                return ast.literal_eval(val)
    except (OSError, SyntaxError, ValueError):
        pass
    return {}


def bundle_map(addon_dirs):
    """{realpath: {bundle names}} for every file matched by a manifest assets entry.
    'remove' directives are ignored; ('include', x) is not expanded (bundle-in-bundle)."""
    mods = {}
    for r in addon_dirs:
        if os.path.exists(os.path.join(r, "__manifest__.py")):
            mods[os.path.basename(r)] = r
        elif os.path.isdir(r):
            for m in os.listdir(r):
                if os.path.exists(os.path.join(r, m, "__manifest__.py")):
                    mods.setdefault(m, os.path.join(r, m))
    res = collections.defaultdict(set)
    for mname, mdir in mods.items():
        assets = load_manifest(mdir).get("assets") or {}
        if not isinstance(assets, dict):
            continue
        for bundle, entries in assets.items():
            for e in entries:
                pat = None
                if isinstance(e, str):
                    pat = e
                elif isinstance(e, (tuple, list)) and e and e[0] in ("prepend", "append", "before", "after", "replace"):
                    pat = e[-1]
                if not isinstance(pat, str) or not (pat.endswith(STYLE_EXT) or pat.endswith("*")):
                    continue
                pat = pat.lstrip("/")
                first, _, rest = pat.partition("/")
                base = mods.get(first)
                if base is None or not rest:
                    continue
                for f in glob.glob(os.path.join(base, rest), recursive=True):
                    if f.endswith(STYLE_EXT):
                        res[os.path.realpath(f)].add(bundle)
    return res


REPORT_RX = re.compile(r"report|pdf|print", re.I)
MAIL_FILE_RX = re.compile(r"mail", re.I)  # e-mail clients (Outlook, -ms-text-size-adjust) keep legacy prefixes too


def report_flag(path, bmap):
    b = bmap.get(os.path.realpath(path))
    if b:
        return any(REPORT_RX.search(x) for x in b) or bool(MAIL_FILE_RX.search(os.path.basename(path))), sorted(b)
    return bool(REPORT_RX.search(os.path.basename(path)) or MAIL_FILE_RX.search(os.path.basename(path))), []


# --------------------------------------------------------------------------- findings
def F(id_, file, line, element, snippet, confidence, note, **extra):
    d = {"id": id_, "file": file, "line": line, "element": element,
         "snippet": " ".join(snippet.split())[:200], "confidence": confidence, "note": note}
    d.update(extra)
    return d


FALLBACK_HINT = re.compile(r"var\(|calc\(|color-mix|env\(|min\(|max\(|clamp\(|\d(?:d|l|s)v(?:h|w|min|max)\b|-webkit-|-moz-|-ms-|grab|fallback|support", re.I)


def check_decls(blocks, comments, rel, out):
    for b in blocks:
        if b.sel.startswith(("@font-face", "@mixin", "@function")) and b.sel.startswith("@font-face"):
            continue
        seen = {}
        for text, ln in b.decls:
            m = re.match(r"^(-{0,2}[a-zA-Z_][\w-]*)\s*:(?!:)\s*(.*)$", text, re.S)
            if not m or text.startswith(("@", "$", "&")) or "#{" in m.group(1):
                continue
            prop, val = m.group(1), re.sub(r"\s+", " ", m.group(2)).strip()
            if prop in seen:
                oval, oln = seen[prop]
                if oval == val:
                    out.append(F("CSS-09", rel, ln, b.sel, "%s: %s" % (prop, val), "High",
                                 "identical declaration already at line %d of the same rule" % oln))
                else:
                    cm = any(oln - 3 <= c[1] and c[0] <= ln and re.search(r"fallback|support|older|legacy|safari|firefox|ie\b", c[2], re.I) for c in comments)
                    if cm or FALLBACK_HINT.search(val) or FALLBACK_HINT.search(oval):
                        pass  # deliberate cascade fallback
                    else:
                        imp1, imp2 = "!important" in oval, "!important" in val
                        note = "overrides line %d (%s: %s) in the same rule; the earlier one never applies" % (oln, prop, oval[:40])
                        if imp1 and not imp2:
                            note = "line %d is !important so THIS later declaration never applies" % oln
                        out.append(F("CSS-09", rel, ln, b.sel, "%s: %s" % (prop, val), "Medium", note))
            seen[prop] = (val, ln)


def check_selectors(blocks, rel, out):
    bodies = {}
    for b in blocks:
        if b.is_at or b.sel.startswith("%"):
            continue
        parts = split_sel(b.sel)
        c = collections.Counter(re.sub(r"\s+", " ", p) for p in parts)
        for p, k in c.items():
            if k > 1:
                out.append(F("CSS-10", rel, b.line, b.sel, b.sel, "High", "selector '%s' listed %d times in the same selector list" % (p, k)))
        if b.kids or not b.decls:
            continue
        ctx = tuple(a.sel for a in b.ancestors())
        sig = tuple(re.sub(r"\s+", " ", t) for t, _ in b.decls)
        key = (ctx, re.sub(r"\s+", " ", b.sel))
        if key in bodies and bodies[key][1] == sig:
            out.append(F("CSS-10", rel, b.line, b.sel, b.sel, "Medium",
                         "same selector and identical body already at line %d (same parent): redundant unless a rule between them overrides it" % bodies[key][0]))
        bodies.setdefault(key, (b.line, sig))


def check_empty(blocks, comments, rel, out):
    for b in blocks:
        if b.decls or b.kids or b.sel.startswith(("@mixin", "@function", "@include")):
            continue
        has_comment = any(b.line <= c[0] <= b.end for c in comments)
        kind = "empty @-rule" if b.is_at else "empty rule"
        if b.is_at and not b.sel.startswith(("@media", "@supports", "@if", "@else", "@each", "@for", "@layer", "@container")):
            continue
        out.append(F("CSS-11", rel, b.line, b.sel, b.sel + " {}", "Medium" if has_comment else "High",
                     "%s%s; an empty rule may be kept as an @extend target, check %%placeholders" % (kind, " (contains only comments)" if has_comment else "")))


# prefixed property (without prefix) => obsolete if the unprefixed property is universally supported
OBSOLETE_PROPS = set("""transition transition-property transition-duration transition-delay transition-timing-function
transform transform-origin transform-style animation animation-name animation-duration animation-delay
animation-iteration-count animation-direction animation-fill-mode animation-timing-function animation-play-state
box-shadow border-radius box-sizing filter flex flex-grow flex-shrink flex-basis flex-direction flex-wrap flex-flow
align-items align-self align-content justify-content order opacity column-count column-gap column-width
columns background-size border-image perspective backface-visibility""".split())
OBSOLETE_VALUE_RX = re.compile(
    r"-(?:webkit|moz|o|ms)-(?:calc|linear-gradient|radial-gradient|flex|inline-flex|flexbox|inline-flexbox|sticky|fit-content|min-content|max-content)\b|"
    r"-(?:webkit|moz)-(?:box|inline-box)\b|-webkit-transform|-moz-transform", re.I)
KEEP_PREFIXED = re.compile(r"^-(webkit|moz)-(line-clamp|box-orient|appearance|mask|text-fill-color|text-stroke|font-smoothing|osx-font-smoothing|tap-highlight-color|text-size-adjust|backdrop-filter|background-clip|print-color-adjust|box-decoration-break|user-select|box-direction|box-pack|box-align)")


def check_prefix(blocks, rel, out, report):
    for b in blocks:
        props = {re.match(r"^(-{0,2}[a-zA-Z][\w-]*)", t).group(1) for t, _ in b.decls
                 if re.match(r"^(-{0,2}[a-zA-Z][\w-]*)\s*:(?!:)", t) and not t.startswith(("@", "$", "&"))} if b.decls else set()
        has_clamp = any(p.startswith("-webkit-line-clamp") or p.startswith("-webkit-box-orient") for p in props)
        if b.sel.startswith(("@-webkit-", "@-moz-", "@-o-", "@-ms-")):
            std = b.sel.replace(b.sel.split()[0], "@" + b.sel.split()[0].lstrip("@").split("-", 2)[2])
            out.append(F("CSS-12", rel, b.line, b.sel, b.sel, "High" if not report else "Low",
                         "prefixed at-rule; the unprefixed form is universally supported", report_bundle=report))
        for text, ln in b.decls:
            m = re.match(r"^(-{0,2}[a-zA-Z][\w-]*)\s*:(?!:)\s*(.*)$", text, re.S)
            if not m or text.startswith(("@", "$", "&")):
                continue
            prop, val = m.group(1), m.group(2)
            if prop.startswith("--"):
                continue
            reason = None
            pm = re.match(r"^-(webkit|moz|ms|o)-(.+)$", prop)
            if pm and not KEEP_PREFIXED.match(prop):
                if pm.group(1) in ("ms", "o"):
                    reason = "-%s- properties belong to IE/legacy Edge/Presto: dead" % pm.group(1)
                elif pm.group(2) in OBSOLETE_PROPS or pm.group(2).startswith(("box-", "flex", "align-", "justify-", "transition", "transform", "animation", "border-radius")):
                    reason = "legacy prefixed property, the unprefixed one is universally supported"
            if pm is None and prop == "display" and re.match(r"^-(ms|o)-", val.strip()):
                reason = "never existed (-ms-/-o- display value)"
            elif pm is None and OBSOLETE_VALUE_RX.search(val) and not (has_clamp and "box" in val):
                reason = "prefixed value: unprefixed form universally supported"
            if reason:
                std_present = (pm is not None and pm.group(2) in props) or (pm is None)
                conf = "High" if std_present and not report else "Medium"
                if report:
                    conf = "Low"
                out.append(F("CSS-12", rel, ln, b.sel, "%s: %s" % (prop, val), conf, reason + ("; file is in a report/pdf bundle: old wkhtmltopdf (QtWebKit) needs prefixes, keep" if report else ""),
                             report_bundle=report))
        # prefixed pseudo selectors
        if not b.is_at:
            for ps in re.findall(r"::?-(?:moz|ms|o)-selection|::-moz-placeholder|:-ms-input-placeholder|::-ms-[\w-]+|:-moz-placeholder", b.sel):
                out.append(F("CSS-12", rel, b.line, b.sel, b.sel, "Medium" if not report else "Low",
                             "obsolete prefixed pseudo %s (::selection / ::placeholder are unprefixed)" % ps, report_bundle=report))


REMOVAL_RX = re.compile(
    r"\b(TODO|FIXME|XXX|HACK)\b.{0,80}|remove\s+(it\s+)?(in|once|when|after)|\bshould\s+be\s+(removed|deleted)|\bto\s+be\s+removed|"
    r"\b(no longer|not\s+anymore)\s+(used|needed)|\bunused\b|\bobsolete\b|\bdeprecated\b|\blegacy\b|compat\w*\s*(with|<=|before)|\buseless\b|kept\s+for", re.I)
REMOVAL_STRONG = re.compile(r"remove|delete|clean|useless|unused|obsolete|no longer|deprecated|master", re.I)
CODE_LINE_RX = re.compile(r"^\s*([\w-]+\s*:\s*[^;{}]+;|\$[\w-]+\s*:.*|@(include|extend|import|use)\b.*|[.#&%][^{}]*\{[^{}:]*:[^{}]*\}?|[.#&%][^{}]*\{|\})\s*$")
DOC_RX = re.compile(r"example|e\.g\.|usage|@param|@return|@mixin|@function|scss-docs|syntax|source|license|copyright|sourceMappingURL", re.I)


def merge_line_comments(comments):
    merged, cur = [], None
    for c in comments:
        if c[3] == "line" and cur and cur[3] == "line" and c[0] == cur[1] + 1:
            cur = (cur[0], c[1], cur[2] + "\n" + c[2], "line")
        else:
            if cur:
                merged.append(cur)
            cur = c
    if cur:
        merged.append(cur)
    return merged


def check_comments(comments, rel, out):
    for first, last, text, kind in merge_line_comments(comments):
        lines = [l for l in text.split("\n") if l.strip()]
        if not lines:
            continue
        code = sum(1 for l in lines if CODE_LINE_RX.match(l))
        braces = "{" in text and "}" in text
        if (braces or code >= 2 or (code == 1 and len(lines) == 1 and re.match(r"^\s*([\w-]+\s*:\s*[^;{}]+;|\$[\w-]+\s*:.*)\s*$", lines[0]))) \
                and not DOC_RX.search(text) and code / len(lines) >= 0.5:
            conf = "Medium" if (braces or code >= 2) else "Low"
            out.append(F("CSS-15", rel, first, "comment", " ".join(lines)[:200], conf,
                         "comment contains CSS/SCSS code (%d of %d lines); read it, then delete if not documentation" % (code, len(lines))))
            continue
        m = REMOVAL_RX.search(text)
        if m and (REMOVAL_STRONG.search(m.group(0)) or m.group(1)):
            strong = bool(re.search(r"\b(TODO|FIXME|XXX)\b|remove\s+(it\s+)?(in|once|when|after)|should\s+be\s+(removed|deleted)|to\s+be\s+removed|obsolete|no longer|deprecated", text))
            out.append(F("CSS-16", rel, first, "comment", " ".join(lines)[:200], "Medium" if strong else "Low",
                         "removal/obsolescence marker: check whether the styled thing still exists"))


def check_if(root_blocks, comments, rel, text_stripped, out, all_flags):
    """Constant-flag @if. all_flags: {var: count of definitions in the scanned corpus} when known."""
    flag_re = re.compile(r"^\$([\w-]+)\s*:\s*(true|false)\s*(!default)?\s*$")
    top = {}
    cnt = collections.Counter()
    for b in root_blocks:
        for t, ln in b.decls:
            m = flag_re.match(t)
            if m:
                cnt[m.group(1)] += 1
                top[m.group(1)] = (m.group(2), bool(m.group(3)), ln)
    for b in root_blocks:
        if not b.sel.startswith(("@if", "@else if")):
            continue
        cond = b.sel.split(None, 1)[1].strip() if " " in b.sel else ""
        c = re.sub(r"[()\s]", "", cond)
        if c in ("true", "false", "1==1", "1==0", "nottrue", "notfalse"):
            out.append(F("CSS-14", rel, b.line, b.sel, b.sel, "High", "literal constant condition: one branch is dead"))
            continue
        m = re.fullmatch(r"(?:not)?\$([\w-]+)", c)
        if m and m.group(1) in top and cnt[m.group(1)] == 1:
            val, isdef, dl = top[m.group(1)]
            total = all_flags.get(m.group(1)) if all_flags is not None else None
            if isdef:
                continue  # !default flag: designed to be overridden by other bundles/themes
            if total is not None and total > 1:
                continue
            out.append(F("CSS-14", rel, b.line, b.sel, "%s ... $%s: %s (line %d)" % (b.sel, m.group(1), val, dl),
                         "Medium" if total == 1 else "Low",
                         "flag $%s is assigned a literal %s once, without !default%s; check ir.asset/DB-stored scss and Python regex rewrites" %
                         (m.group(1), val, "" if total == 1 else " (other files not checked, pass --roots)")))


# --------------------------------------------------------------------------- repo-wide pass
CORPUS_EXT = (".xml", ".js", ".ts", ".py", ".html", ".csv", ".md", ".json", ".txt", ".mjs", ".rst", ".mako")
TOKEN_RX = re.compile(r"[A-Za-z0-9_\-]+")
DYN_MARK_RX = re.compile(r"(?<=[_\-])(?:\$\{|\{\{|#\{|%s|\{\w*\}|\{\}|['\"]\s*\+)")
BACK_RX = re.compile(r"[A-Za-z0-9_\-]+$")


def dyn_prefixes(s):
    """Names that code builds by concatenation/interpolation: 'o_field_${x}', "o_x_" + y, 'o_x_%s'."""
    for m in DYN_MARK_RX.finditer(s):
        b = BACK_RX.search(s[max(0, m.start() - 80):m.start()])
        if b and len(b.group(0)) > 4:
            yield b.group(0)
THIRD_PARTY = re.compile(r"^(fa-|oi-|btn-|bs-|select2|ui-|fc-|ace_|note-|tox-|cm-|ql-|dropdown-|modal-|nav-|navbar-|card-|badge-|list-group-|col-|offcanvas-|popover-|tooltip-|toast-|carousel-|pagination-|progress-|table-|accordion-|alert-|form-|input-group)")


def is_test_path(p):
    return "/tests/" in p or "/static/tests" in p or "/tours/" in p or ".test." in p or p.endswith("_test.py")


def walk_files(roots, exts, skip_lib):
    for r in roots:
        for dp, dn, fn in os.walk(r):
            dn[:] = [d for d in dn if d not in ("node_modules", ".git", "i18n", "locale", "__pycache__", "doc")
                     and not (skip_lib and d == "lib")]
            for f in fn:
                if f.endswith(exts):
                    yield os.path.join(dp, f)


def read(p):
    try:
        with open(p, encoding="utf-8", errors="ignore") as fh:
            return fh.read()
    except OSError:
        return ""


def quick_strip(s, scss):
    """Regex comment removal, good enough for counting references (the exact lexer is used on target files)."""
    s = re.sub(r"/\*.*?\*/", "", s, flags=re.S)
    if scss:
        s = re.sub(r"(?<![:\"'(])//[^\n]*", "", s)
    return s


def class_of_selector(res_sel):
    s = re.sub(r":(?:not|is|where|has)\([^)]*\)", "", res_sel)  # a dead class inside :not() is harmless
    s = re.sub(r"\[[^\]]*\]", "", s)
    s = re.sub(r"\\.", "", s)
    return re.findall(r"\.(-?[A-Za-z_][\w-]*)", s)


def collect_classes(blocks):
    """[(class, line, raw selector, resolved selectors, block)] for classes introduced by a block's own selector."""
    res = []
    for b in blocks:
        if b.is_at or b.sel.startswith("%") or in_kind(b, ("@keyframes", "@-webkit-keyframes", "@font-face")):
            continue
        parent = b.parent.res if (b.parent is not None and b.parent.res) else [""]
        pset = set()
        for p in parent:
            pset.update(class_of_selector(p))
        for full in b.res:
            raw_has_interp = "#{" in b.sel
            for c in class_of_selector(re.sub(r"#\{[^}]*\}", "\x00", full).replace("\x00", "")):
                if c in pset:
                    continue
                res.append((c, b.line, b.sel, b.res, b, raw_has_interp))
    return res


def repo_pass(files, roots, out, relf, bmap):
    """files: target style files. Candidate CSS-01/03/05/07/08 against the corpus under roots."""
    # 1. parse targets
    tgt = {}
    for p in files:
        s = read(p)
        stripped, comments = lex(s, p.endswith(".scss"))
        root = parse_tree(stripped)
        resolve(root)
        tgt[p] = (stripped, root)
    cls_c, var_c, mix_c, fun_c, prop_c = {}, {}, {}, {}, {}
    for p, (stripped, root) in tgt.items():
        for item in collect_classes(list(walk(root))):
            cls_c.setdefault(item[0], []).append((p,) + item[1:])
        for b in [root] + list(walk(root)):
            depth = sum(1 for _ in b.ancestors())
            for t, ln in b.decls:
                m = re.match(r"^\$([\w-]+)\s*:\s*(.*)$", t, re.S)
                if m:
                    var_c.setdefault(m.group(1).replace("_", "-"), []).append((p, ln, depth, "!default" in m.group(2), t))
                m = re.match(r"^(--[\w-]+)\s*:", t)
                if m:
                    prop_c.setdefault(m.group(1), []).append((p, ln, b))
            if b.sel.startswith("@mixin "):
                mix_c.setdefault(re.match(r"@mixin\s+([\w-]+)", b.sel).group(1).replace("_", "-"), []).append((p, b.line))
            if b.sel.startswith("@function "):
                fun_c.setdefault(re.match(r"@function\s+([\w-]+)", b.sel).group(1).replace("_", "-"), []).append((p, b.line))
    # 2. uses in all style files (including lib)
    var_defs = collections.Counter({k: len(v) for k, v in var_c.items()})
    var_use, inc_use, fun_use, propvar_use = collections.Counter(), collections.Counter(), collections.Counter(), set()
    all_defs_global = collections.Counter()
    flag_def_global = collections.Counter()
    for p in walk_files(roots, STYLE_EXT, skip_lib=False):
        s = quick_strip(read(p), p.endswith(".scss"))
        for m in re.finditer(r"\$([\w-]+)", s):
            var_use[m.group(1).replace("_", "-")] += 1
        for m in re.finditer(r"^\s*\$([\w-]+)\s*:", s, re.M):
            all_defs_global[m.group(1).replace("_", "-")] += 1
            if re.match(r"\s*(true|false)\b", s[m.end():m.end() + 10]):
                flag_def_global[m.group(1)] += 1
        for m in re.finditer(r"@include\s+(?:[\w-]+\.)?([\w-]+)", s):
            inc_use[m.group(1).replace("_", "-")] += 1
        for m in re.finditer(r"(?<![\w$@.-])([a-zA-Z_][\w-]*)\s*\(", s):
            fun_use[m.group(1).replace("_", "-")] += 1
        for m in re.finditer(r"var\(\s*(--[\w-]+)", s):
            propvar_use.add(m.group(1))
    # 3. non-style corpus: class tokens, dyn prefixes, names
    wanted = set(cls_c) | {v for v in var_c} | {m for m in mix_c} | {f for f in fun_c} | set(prop_c)
    seen_prod, seen_test, dyn = set(), set(), set()
    unbundled = [p for p in files if not bmap.get(os.path.realpath(p))]
    unbundled_names = {os.path.basename(p) for p in unbundled}
    referenced_names = set()
    for p in walk_files(roots, CORPUS_EXT, skip_lib=False):
        s = read(p)
        if len(s) > 3000000:
            continue
        toks = set(TOKEN_RX.findall(s)) & wanted
        (seen_test if is_test_path(p) else seen_prod).update(toks)
        dyn.update(dyn_prefixes(s))
        for nm in unbundled_names:
            if nm in s:
                referenced_names.add(nm)
    for p in unbundled:
        if os.path.basename(p) not in referenced_names:
            nm = os.path.basename(p)
            low = bool(re.match(r"^\d{3}\.", nm)) or nm.startswith("user_custom")
            out.append(F("CSS-06", relf(p), 1, nm, nm, "Low" if low else "Medium",
                         "style file matched by no manifest assets entry and its file name appears in no xml/js/py under the roots "
                         "(ir.asset records, <link>, JS loaders and website data-vcss are covered by that text search)%s" %
                         ("; snippet version / user_custom file: loaded by website machinery" if low else ""),
                         bundles=[]))
    dead_classes = {c for c in cls_c if c not in seen_prod and c not in seen_test}
    test_only = {c for c in cls_c if c not in seen_prod and c in seen_test}
    cand = dead_classes | test_only
    # 4. emit CSS-01
    for c in sorted(cand):
        reasons = []
        if c.endswith(("_", "-")):
            reasons.append("trailing separator (interpolated name)")
        pre = [d for d in dyn if c.startswith(d) and len(d) >= 5]
        if pre:
            reasons.append("dynamic prefix %r built in code" % max(pre, key=len))
        if re.match(r"^o_(?:[a-z0-9_]+_)?(?:view|form_view|list_view|kanban_view)$", c) or re.match(r"^o_[a-z_]+_(?:field_widget|widget)$", c):
            reasons.append("view/widget root class derived from registry key")
        if c.startswith("oe_"):
            reasons.append("legacy oe_* user-content class (may live in stored HTML / custom code)")
        if c.startswith("o_field_"):
            reasons.append("o_field_<widget> class built from widget name")
        if re.search(r"[-_]\d+$", c):
            reasons.append("numeric suffix series")
        done = set()
        for (p, ln, raw, res, blk, interp) in cls_c[c]:
            if (p, ln) in done:
                continue
            done.add((p, ln))
            if interp:
                reasons = reasons + ["selector uses #{} interpolation"]
            full_dead = all(any(x in cand for x in class_of_selector(r)) for r in res)
            note = ("class '%s' appears in no xml/js/ts/py/csv/json/md under the roots%s; %s" %
                    (c, " outside tests" if c in test_only else "", "the whole rule is dead" if full_dead else "only this selector part is dead"))
            conf = "Low" if reasons else "Medium"
            out.append(F("CSS-01", relf(p), ln, raw, raw, conf, note, dynamic_suspect=bool(reasons), dynamic_reasons=reasons,
                         test_only=c in test_only, rule_fully_dead=full_dead, third_party_suspect=bool(THIRD_PARTY.match(c)), **{"class": c}))
    # 5. variables
    for v, defs in sorted(var_c.items()):
        ndef_total = all_defs_global.get(v, len(defs))
        uses = var_use.get(v, 0) - ndef_total  # references minus definition tokens
        # definitions whose RHS reads the same var ($x: $x + 1) are counted as use above
        local = all(d[2] > 0 for d in defs)
        if local:
            # block scoped ($-x, loop vars): count per file, reads minus definitions in that file
            uses = 0
            for f_ in {d[0] for d in defs}:
                txt = tgt[f_][0]
                n_def = sum(1 for d in defs if d[0] == f_)
                uses += len(re.findall(r"\$%s(?![\w-])" % re.escape(v).replace("\\-", "[-_]"), txt)) - n_def
        if uses > 0:
            continue
        in_non_style = v in seen_prod or v in seen_test
        reasons = []
        if in_non_style:
            reasons.append("name appears in non-style code (Python/JS/XML string use)")
        public = any(d[3] for d in defs) and re.search(r"variables|primary|secondary|bootstrap", defs[0][0])
        if public:
            reasons.append("public !default API variable (extension point for other modules/themes)")
        for (p, ln, depth, dflt, t) in defs:
            out.append(F("CSS-03", relf(p), ln, "$" + v, t, "Low" if reasons else "Medium",
                         "$%s is never read in any scss/css under the roots (bundle-set check still required)" % v,
                         dynamic_suspect=bool(reasons), dynamic_reasons=reasons, scoped=depth > 0, public_api=bool(public)))
    # 6. mixins / functions
    for kind, defs_map, used in (("mixin", mix_c, inc_use), ("function", fun_c, fun_use)):
        for n, defs in sorted(defs_map.items()):
            uses = used.get(n, 0)
            if kind == "function":
                uses -= len(defs)  # definition 'name(' token
            if uses > 0:
                continue
            reasons = []
            if n in seen_prod:
                reasons.append("name appears in non-style code")
            for (p, ln) in defs:
                if re.search(r"utils|mixins|variables|functions", os.path.basename(p)):
                    reasons.append("defined in a shared library file: public API for other modules")
                    break
            for (p, ln) in defs:
                out.append(F("CSS-05", relf(p), ln, "@%s %s" % (kind, n), "@%s %s" % (kind, n), "Low" if reasons else "Medium",
                             "@%s %s is never %s under the roots" % (kind, n, "@included" if kind == "mixin" else "called"),
                             dynamic_suspect=bool(reasons), dynamic_reasons=reasons))
    # 7. custom properties never read
    for name, defs in sorted(prop_c.items()):
        if "#{" in name or name in propvar_use or name in seen_prod or name in seen_test:
            continue
        for (p, ln, blk) in defs:
            dark = ".dark." in os.path.basename(p)
            tp = bool(re.match(r"^--(bs-|accordion|card|btn|dropdown|alert|badge|nav|navbar|modal|list-group|table|progress|toast|tooltip|popover|pagination|offcanvas|breadcrumb|spinner)", name))
            out.append(F("CSS-08" if dark else "CSS-07", relf(p), ln, name, "%s (in %s)" % (name, blk.sel), "Low" if tp else "Medium",
                         "%s is set but never read via var() in any style file, nor named in code%s" % (name, "; dark-mode counterpart of a dead property" if dark else ""),
                         dynamic_suspect=tp, third_party_suspect=tp))
    return {k: v for k, v in flag_def_global.items()}


# --------------------------------------------------------------------------- main
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("target")
    ap.add_argument("--roots", nargs="*", default=None, help="addons dirs for the repo-wide pass and bundle mapping")
    ap.add_argument("--include-tests", action="store_true")
    ns = ap.parse_args(argv)
    roots = [os.path.abspath(r) for r in (ns.roots or [])]
    bad = [r for r in roots if not os.path.isdir(r)]
    if bad:
        sys.exit("--roots: not a directory: %s" % ", ".join(bad))
    target = resolve_target(ns.target, roots)
    if not target:
        sys.exit("cannot resolve %r as a path or module" % ns.target)
    files = list(iter_styles(target, ns.include_tests))
    mdir = module_dir(target)
    bundle_roots = roots or ([os.path.dirname(mdir)] if mdir else [])
    bmap = bundle_map(bundle_roots) if bundle_roots else {}
    out, errors = [], 0
    flag_defs = None
    for p in files:
        rel = os.path.relpath(p)
        try:
            src = read(p)
            stripped, comments = lex(src, p.endswith(".scss"))
            root = parse_tree(stripped)
            resolve(root)
            blocks = list(walk(root))
            report, bundles = report_flag(p, bmap)
            check_decls(blocks, comments, rel, out)
            check_selectors(blocks, rel, out)
            check_empty(blocks, comments, rel, out)
            check_prefix(blocks, rel, out, report)
            check_comments(comments, rel, out)
        except RecursionError:
            errors += 1
            sys.stderr.write("skip %s: too deeply nested\n" % rel)
        except Exception as exc:  # malformed file must not stop the scan
            errors += 1
            sys.stderr.write("skip %s: %s\n" % (rel, exc))
    if roots:
        out_repo = []
        flag_defs = repo_pass(files, roots, out_repo, os.path.relpath, bmap)
        out += out_repo
    # @if needs the global flag definition counts, so run it after the repo pass
    for p in files:
        rel = os.path.relpath(p)
        try:
            stripped, comments = lex(read(p), p.endswith(".scss"))
            root = parse_tree(stripped)
            check_if([root] + list(walk(root)), comments, rel, stripped, out, flag_defs)
        except Exception as exc:
            sys.stderr.write("skip @if %s: %s\n" % (rel, exc))
    out.sort(key=lambda f: (f["file"], f["line"], f["id"]))
    json.dump(out, sys.stdout, indent=1)
    sys.stdout.write("\n")
    sys.stderr.write("%d findings, %d files skipped on error\n" % (len(out), errors))


if __name__ == "__main__":
    main()
