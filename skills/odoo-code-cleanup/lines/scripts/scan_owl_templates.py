#!/usr/bin/env python3
"""Owl 3 component <-> template cross-checker for obsolete-code hunting. Stdlib only, Python 3.10+.

usage: scan_owl_templates.py <addon-path> [--roots DIR,DIR] [--categories JS-07,JS-08,...]
                             [--min-confidence low|medium|high] [--jsonl]

Maps every `static template = "name"` class of the addon to its QWeb template (plus t-inherit extensions
and t-call'd sub-templates, from all roots) and reports:
  JS-07 state keys (this.x = proxy({...})) never read       JS-08 useProps keys never read
  JS-09 attributes passed to a child component but not declared in its useProps
  JS-10 useService()/signal.ref() members never read        JS-11 template `this.<member>` missing on the class chain
  JS-13 `static components` entries never rendered
Roots default to: the addon's parent dir + ./odoo/addons + ./enterprise style siblings found by walking up
(override with --roots or $ODOO_ADDONS_PATH). Every finding is a candidate: apply references/categories_js.md Verify.
Cross-file confirmation uses `rg` when installed (fast), else a slower pure-Python scan.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from xml.parsers import expat

CONF = {"low": 0, "medium": 1, "high": 2}
OWL_BUILTIN = {"props", "env", "__owl__", "render", "setup", "constructor", "willStart", "mounted"}
SKIP_ATTRS = {"class", "style", "position", "id_", "xmlns"}
IDENT = r"[A-Za-z_$][\w$]*"


# ------------------------------------------------------------------ JS lexing
def mask(src):
    """Return (nocomment, masked): comments blanked in both, string/template/regex contents blanked in masked."""
    n = len(src)
    nc = list(src)
    ms = list(src)
    i = 0
    last = ""  # last significant char

    def blank(arr, a, b):
        for k in range(a, b):
            if arr[k] != "\n":
                arr[k] = " "

    stack = []  # for template literals: 'E' expression brace depth counters
    while i < n:
        c = src[i]
        nx = src[i + 1] if i + 1 < n else ""
        if c == "/" and nx == "/":
            j = src.find("\n", i)
            j = n if j < 0 else j
            blank(nc, i, j)
            blank(ms, i, j)
            i = j
            continue
        if c == "/" and nx == "*":
            j = src.find("*/", i + 2)
            j = n if j < 0 else j + 2
            blank(nc, i, j)
            blank(ms, i, j)
            i = j
            continue
        if c in "\"'":
            j = i + 1
            while j < n and src[j] != c and src[j] != "\n":
                j += 2 if src[j] == "\\" else 1
            blank(ms, i + 1, j)
            i = j + 1
            last = c
            continue
        if c == "`":
            j = skip_template(src, i)
            blank(ms, i + 1, j - 1)
            i = j
            last = "`"
            continue
        if c == "/" and last in "(,=:[!&|?{};+-*%<>~^" or (c == "/" and last == "" ):
            j = i + 1
            incls = False
            while j < n and src[j] != "\n":
                if src[j] == "\\":
                    j += 2
                    continue
                if src[j] == "[":
                    incls = True
                elif src[j] == "]":
                    incls = False
                elif src[j] == "/" and not incls:
                    break
                j += 1
            if j < n and src[j] == "/":
                blank(ms, i + 1, j)
                i = j + 1
                last = "/"
                continue
        if not c.isspace():
            last = c
        i += 1
    return "".join(nc), "".join(ms)


def skip_template(src, i):
    """src[i] == '`': return index just after the closing backtick (handles nested ${ } and templates)."""
    n = len(src)
    j = i + 1
    while j < n:
        c = src[j]
        if c == "\\":
            j += 2
            continue
        if c == "`":
            return j + 1
        if c == "$" and j + 1 < n and src[j + 1] == "{":
            depth = 1
            j += 2
            while j < n and depth:
                d = src[j]
                if d == "`":
                    j = skip_template(src, j)
                    continue
                if d in "\"'":
                    k = j + 1
                    while k < n and src[k] != d and src[k] != "\n":
                        k += 2 if src[k] == "\\" else 1
                    j = k + 1
                    continue
                if d == "{":
                    depth += 1
                elif d == "}":
                    depth -= 1
                j += 1
            continue
        j += 1
    return n


def match_close(m, i):
    """m[i] is an opening bracket in masked text; return index of its matching closer (or len)."""
    op = m[i]
    cl = {"{": "}", "(": ")", "[": "]"}[op]
    depth = 0
    for j in range(i, len(m)):
        ch = m[j]
        if ch == op:
            depth += 1
        elif ch == cl:
            depth -= 1
            if depth == 0:
                return j
    return len(m)


def top_view(m):
    """Blank everything nested inside any bracket (delimiters kept)."""
    out = list(m)
    depth = 0
    for k, ch in enumerate(m):
        if ch in "{([":
            if depth > 0:
                out[k] = " "
            depth += 1
        elif ch in "})]":
            depth -= 1
            if depth > 0:
                out[k] = " "
        elif depth > 0 and ch != "\n":
            out[k] = " "
    return "".join(out)


# ------------------------------------------------------------------ class model
class Cls:
    pass


def line_of(text, off):
    return text.count("\n", 0, off) + 1


def object_keys(top, nc, base_off):
    """Keys at depth 1 of an object literal. `top` = top_view of '{...}' text; nc = nocomment text, same offsets."""
    res = []
    for m in re.finditer(r"(?:(?<=[{,])|^)\s*(?:(?P<id>" + IDENT + r")|(?P<q>[\"'])(?P<qs>[ ]*)(?P=q))\s*(?P<next>:|,|\(|\})", top):
        if m.group("id"):
            name, pos = m.group("id"), m.start("id")
        else:
            pos = m.start("q") + 1
            name = nc[pos:pos + len(m.group("qs"))]
        val = None
        if m.group("next") == ":":
            vm = re.match(r"\s*(" + IDENT + r"(?:\.\w+)*)", top[m.end("next"):])
            val = vm.group(1) if vm else None
        res.append((name, base_off + pos, val))
    return res


def obj_keys(ms, nc, ob, ce):
    """Depth-1 keys of the object literal whose braces are ms[ob] / ms[ce]; offsets are absolute (relative to ms)."""
    top = " " + top_view(ms[ob + 1:ce]) + " "
    return object_keys(top, nc[ob:ce + 1], ob)


def parse_classes(path, cache={}):
    if path in cache:
        return cache[path]
    try:
        src = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        cache[path] = None
        return None
    nc, ms = mask(src)
    info = {"path": path, "src": src, "nc": nc, "ms": ms, "classes": {}, "imports": {}}
    for m in re.finditer(r"import\s*\{([^}]*)\}\s*from\s*[\"']([^\"']+)[\"']", nc):
        for part in m.group(1).split(","):
            part = part.strip()
            if not part:
                continue
            nm = part.split(" as ")[-1].strip()
            info["imports"][nm] = (part.split(" as ")[0].strip(), m.group(2))
    for m in re.finditer(r"import\s+(" + IDENT + r")\s+from\s*[\"']([^\"']+)[\"']", nc):
        info["imports"][m.group(1)] = ("default", m.group(2))
    for m in re.finditer(r"(?<![\w$.])class\s+(" + IDENT + r")\s*(?:extends\s+([^{]+?))?\s*\{", ms):
        c = Cls()
        c.name, c.base_expr = m.group(1), (m.group(2) or "").strip()
        c.file = path
        o = m.end() - 1
        e = match_close(ms, o)
        c.start, c.end = o, e
        c.line = line_of(src, m.start())
        c.nc, c.ms = nc[o:e + 1], ms[o:e + 1]
        c.top = " " + top_view(c.ms[1:-1]) + " "  # class body only: the class braces themselves are depth 0
        c.members = set()
        ctop = re.sub(r"\s+", " ", c.top)  # collapse blanked regions: avoids quadratic regex backtracking
        for mm in re.finditer(r"(?<![\w$.])(?:static )?(?:async )?(?:get |set )?\*? ?(#?" + IDENT + r") ?\( ?\) ?\{", ctop):
            c.members.add(mm.group(1))
        for mm in re.finditer(r"(?<![\w$.#])(?:static )?(#?" + IDENT + r") ?(?:=(?!=)|;)", ctop):
            c.members.add(mm.group(1))
        for mm in re.finditer(r"\bthis\.(#?" + IDENT + r")\s*(?:\|\||&&|\?\?)?=(?!=)", c.ms):
            c.members.add(mm.group(1))
        c.dynamic = bool(re.search(r"Object\.assign\(\s*this\b|defineProperty\(\s*this\b", c.ms))
        tm = re.search(r"static\s+template\s*=\s*[\"']([^\"']+)[\"']", c.nc)
        c.template = tm.group(1) if tm else None
        c.template_line = line_of(src, o + tm.start()) if tm else None
        info["classes"][c.name] = c
    cache[path] = info
    return info


# ------------------------------------------------------------------ corpus
class Corpus:
    def __init__(self, roots):
        self.roots = roots
        self.addons = {}  # name -> dir
        for r in roots:
            if not os.path.isdir(r):
                continue
            if os.path.exists(os.path.join(r, "__manifest__.py")):
                self.addons.setdefault(os.path.basename(r.rstrip("/")), r)
                continue
            for d in sorted(os.listdir(r)):
                p = os.path.join(r, d)
                if os.path.exists(os.path.join(p, "__manifest__.py")):
                    self.addons.setdefault(d, p)
        self.rg = None if os.environ.get("OBSOLETE_NO_RG") else shutil.which("rg")
        self._texts = None
        self.templates = {}   # name -> list of dict(file, line, refs[(member,line)], calls[], inherit, ext(bool), comps set, passes[])
        self.ext_by_base = {}
        self.bad_xml = []

    # ---- module resolution
    def resolve(self, spec, from_file):
        if spec.startswith("."):
            base = os.path.normpath(os.path.join(os.path.dirname(from_file), spec))
        elif spec.startswith("@") and "/" in spec:
            addon, rest = spec[1:].split("/", 1)
            d = self.addons.get(addon)
            if not d:
                return None
            base = os.path.join(d, "static", "src", rest)
        else:
            return None
        for cand in (base + ".js", os.path.join(base, "index.js"), base):
            if os.path.isfile(cand):
                return cand
        return None

    def find_class(self, name, info):
        """Class `name` visible from file `info`: same file or via import. Returns Cls or None."""
        if name in info["classes"]:
            return info["classes"][name]
        imp = info["imports"].get(name)
        if not imp:
            return None
        target = self.resolve(imp[1], info["path"])
        if not target:
            return None
        ti = parse_classes(target)
        if not ti:
            return None
        real = imp[0] if imp[0] != "default" else name
        return ti["classes"].get(real)

    def chain(self, cls):
        """List of classes [cls, parent, ...] and whether the chain is fully known."""
        out, seen, known = [], set(), True
        cur = cls
        while cur is not None and id(cur) not in seen:
            seen.add(id(cur))
            out.append(cur)
            b = cur.base_expr
            if not b:
                break
            if not re.fullmatch(IDENT, b):
                known = False
                break
            info = parse_classes(cur.file)
            nxt = self.find_class(b, info)
            if nxt is None:
                imp = info["imports"].get(b)
                if not (imp and imp[1] == "@odoo/owl") and b not in ("Component", "Object", "Error", "Array"):
                    known = False
                break
            cur = nxt
        return out, known

    # ---- templates
    def index_templates(self):
        for name, d in self.addons.items():
            src = os.path.join(d, "static", "src")
            for dp, dn, fn in os.walk(src):
                dn[:] = [x for x in dn if x not in ("lib", "node_modules")]
                for f in fn:
                    if f.endswith(".xml"):
                        self.parse_xml(os.path.join(dp, f))

    def parse_xml(self, path):
        try:
            data = open(path, "rb").read()
        except OSError:
            return
        if b"t-name" not in data and b"t-inherit" not in data:
            return
        p = expat.ParserCreate()
        p.buffer_text = True
        stack = []       # entries: template record or None
        cur = [None]
        owner = self

        def start(tag, attrs):
            line = p.CurrentLineNumber
            tname = attrs.get("t-name")
            inh = attrs.get("t-inherit")
            if cur[0] is None and (tname or inh):
                mode = attrs.get("t-inherit-mode", "primary" if tname else "extension")
                rec = {"file": path, "line": line, "name": tname or inh, "inherit": inh, "ext": inh is not None and (not tname or mode == "extension"),
                       "refs": [], "calls": [], "comps": set(), "dyn_comp": False, "passes": []}
                if rec["ext"]:
                    owner.ext_by_base.setdefault(inh, []).append(rec)
                if tname:
                    owner.templates.setdefault(tname, []).append(rec)
                cur[0] = rec
                stack.append(rec)
            else:
                stack.append(None)
            rec = cur[0]
            if rec is None:
                return
            for k, v in attrs.items():
                for m in re.finditer(r"\bthis\.(" + IDENT + r")", v):
                    if re.match(r"\s*(?:\|\||&&|\?\?)?=(?!=)", v[m.end():]):
                        continue  # member assigned from the template (e.g. getRef="(ref) => this.x = ref")
                    rec["refs"].append((m.group(1), line))
                if k == "t-call":
                    rec["calls"].append(v)
                if k == "t-component":
                    if re.fullmatch(IDENT, v):
                        rec["comps"].add(v)
                    else:
                        rec["dyn_comp"] = True
            if tag[:1].isupper():
                rec["comps"].add(tag)
                rec["passes"].append((tag, line, {k: v for k, v in attrs.items()}))

        def end(tag):
            r = stack.pop()
            if r is not None and r is cur[0]:
                cur[0] = None

        p.StartElementHandler = start
        p.EndElementHandler = end
        try:
            p.Parse(data, True)
        except expat.ExpatError:
            self.bad_xml.append(path)

    def eff_template(self, name):
        """All template records contributing to `name`: itself, t-inherit chain, extensions, t-call closure."""
        seen, out, todo = set(), [], [name]
        while todo:
            n = todo.pop()
            if n in seen:
                continue
            seen.add(n)
            recs = [r for r in self.templates.get(n, []) if not r["ext"] or True] + self.ext_by_base.get(n, [])
            uniq = []
            for r in recs:
                if all(r is not u for u in uniq):
                    uniq.append(r)
            for r in uniq:
                out.append(r)
                todo.extend(r["calls"])
                if r["inherit"] and not r["ext"]:
                    todo.append(r["inherit"])
        return out

    # ---- global occurrence search
    def count_word(self, word, exclude_files=()):
        """Number of lines (js/xml, all roots) containing `word` as a whole word, excluding files in exclude_files."""
        tot = 0
        for path, n in self._rg_counts(r"\b" + re.escape(word) + r"\b").items():
            if path not in exclude_files:
                tot += n
        return tot

    def any_match(self, pattern, exclude_files=()):
        return any(p not in exclude_files for p in self._rg_counts(pattern))

    def _rg_counts(self, pattern):
        dirs = [os.path.join(d, "static") for d in self.addons.values() if os.path.isdir(os.path.join(d, "static"))]
        if self.rg:
            cmd = [self.rg, "-P", "-c", "--no-messages", "-g", "*.js", "-g", "*.xml", "-g", "!**/lib/**", "-e", pattern] + dirs
            res = subprocess.run(cmd, capture_output=True, text=True)
            out = {}
            for l in res.stdout.splitlines():
                f, _, n = l.rpartition(":")
                if n.isdigit():
                    out[os.path.abspath(f)] = int(n)
            return out
        if self._texts is None:
            self._texts = {}
            for d in dirs:
                for dp, dn, fn in os.walk(d):
                    dn[:] = [x for x in dn if x != "lib"]
                    for f in fn:
                        if f.endswith((".js", ".xml")):
                            p = os.path.join(dp, f)
                            try:
                                self._texts[os.path.abspath(p)] = open(p, encoding="utf-8", errors="replace").read()
                            except OSError:
                                pass
        rx = re.compile(pattern)
        return {p: len(rx.findall(t)) for p, t in self._texts.items() if rx.search(t)}


# ------------------------------------------------------------------ checks
def run(addon, roots, cats):
    addon = os.path.abspath(addon)
    corpus = Corpus(roots)
    corpus.index_templates()
    findings = []

    def emit(id_, c, line, conf, note, member="", end=None, snippet=None):
        if id_ not in cats:
            return
        findings.append({"id": id_, "file": c.file if hasattr(c, "file") else c, "line": line, "end_line": end or line,
                         "method": f"{c.name}.{member}" if member and hasattr(c, "name") else getattr(c, "name", ""),
                         "snippet": snippet or "", "confidence": conf, "note": note})

    jsfiles = []
    for dp, dn, fn in os.walk(os.path.join(addon, "static", "src")):
        dn[:] = [x for x in dn if x not in ("lib", "node_modules")]
        jsfiles += [os.path.join(dp, f) for f in sorted(fn) if f.endswith(".js")]
    skipped = {"unknown_base": 0, "no_template": 0}
    for f in jsfiles:
        info = parse_classes(f)
        if not info:
            continue
        lines = info["src"].split("\n")
        for c in info["classes"].values():
            if not c.template:
                continue
            tpls = corpus.eff_template(c.template)
            if not tpls:
                skipped["no_template"] += 1
                continue
            chain, known = corpus.chain(c)
            members = set(OWL_BUILTIN)
            dyn = False
            for k in chain:
                members |= k.members
                dyn = dyn or k.dynamic
            own_files = {os.path.abspath(k.file) for k in chain} | {os.path.abspath(t["file"]) for t in tpls}
            snip = lambda ln: lines[ln - 1].strip()[:200] if 0 < ln <= len(lines) else ""

            # ---- JS-11 template member missing
            if "JS-11" in cats and known and not dyn:
                seen = set()
                for t in tpls:
                    if not os.path.abspath(t["file"]).startswith(addon + os.sep):
                        continue  # extensions living in other addons are that addon's responsibility
                    for mem, ln in t["refs"]:
                        if mem in members or mem in seen:
                            continue
                        seen.add(mem)
                        defined = corpus.any_match(r"\b" + re.escape(mem) + r"\b", exclude_files={os.path.abspath(t["file"])})
                        if not defined:
                            conf, why = "high", "the name appears in no JS/XML file of the roots"
                        else:
                            def_like = corpus.any_match(r"(?m)^\s*(?:static\s+)?(?:async\s+|get\s+|set\s+)?" + re.escape(mem) + r"\s*(?:\(|=|;)|this\." + re.escape(mem) + r"\s*=(?!=)", exclude_files={os.path.abspath(t["file"])})
                            conf, why = ("low", "a member of that name exists elsewhere (subclass, patch, mixin?)") if def_like else ("medium", "name occurs elsewhere but is never defined as a member")
                        findings.append({"id": "JS-11", "file": t["file"], "line": ln, "end_line": ln, "method": f"{c.name}.{mem}",
                                         "snippet": f"this.{mem}  (template {c.template}, class {c.name} at {os.path.relpath(c.file)}:{c.line})",
                                         "confidence": conf,
                                         "note": f"`this.{mem}` is not a member of {c.name} or its known ancestors: always undefined in the template ({why})"})
            elif "JS-11" in cats and not known:
                skipped["unknown_base"] += 1

            tmpl_refs_text = None  # lazily built text of all this.X refs in templates

            def tmpl_has(rx):
                return any(rx.search(m) for m in tpl_reads(tpls))

            # ---- JS-07 state keys never read
            if "JS-07" in cats:
                for sm in re.finditer(r"(?:\bthis\.)?(" + IDENT + r")\s*=\s*(?:proxy|useState)\(\s*\{", c.ms):
                    var = sm.group(1)
                    ob = sm.end() - 1
                    ce = match_close(c.ms, ob)
                    obj_top = top_view(c.ms[ob:ce + 1])
                    for key, off, _ in obj_keys(c.ms, c.nc, ob, ce):
                        kre = re.escape(key)
                        asg = r"(?:\s*(?:=(?!=)|\+=|-=|\|\|=|\?\?=|\+\+|--))"
                        rd = re.compile(r"(?<![\w$])(?:this\.)?" + re.escape(var) + r"\??\." + kre + r"\b(?!\s*(?:=(?!=)|\+=|-=|\|\|=|\?\?=))")
                        wr = re.compile(r"(?<![\w$])(?:this\.)?" + re.escape(var) + r"\??\." + kre + r"\b" + asg)
                        reads = sum(len(rd.findall(k.nc)) for k in chain) + sum(1 for t in tpls for m_ in tpl_reads(t) if rd.search(m_))
                        writes = sum(len(wr.findall(k.nc)) for k in chain)
                        esc = re.search(r"(?:[=(,]|\.\.\.|\bObject\.\w+\(|JSON\.\w+\()\s*(?:this\.)?" + re.escape(var) + r"\s*[,);]|=\s*(?:this\.)?" + re.escape(var) + r"\s*;|t-props=\"this\." + re.escape(var) + r"\"|\{[^}]*\}\s*=\s*(?:this\.)?" + re.escape(var) + r"\b|\bthis\." + re.escape(var) + r"\)", "\n".join(k.nc for k in chain) + "\n" + "\n".join(m_ for t in tpls for m_ in tpl_reads(t, raw=True)))
                        if reads or esc:
                            continue
                        other = corpus.any_match(r"(?<![\w$])(?:this\.)?" + re.escape(var) + r"\??\." + kre + r"\b", exclude_files=own_files)
                        if other:
                            continue
                        ln = line_of(info["src"], c.start + off)
                        emit("JS-07", c, ln, "high" if writes == 0 else "medium",
                             f"state key `{key}` of `{var}` is " + ("never read nor written" if writes == 0 else f"written ({writes}x) but never read")
                             + " in the class chain, its templates or any other file", member=f"{var}.{key}", snippet=snip(ln))

            # ---- JS-08 props declared but never read
            if "JS-08" in cats:
                all_nc = "\n".join(k.nc for k in chain)
                all_tp = "\n".join(m_ for t in tpls for m_ in tpl_reads(t, raw=True))
                spread = re.search(r"\.\.\.\s*(?:this\.)?props\b|t-props=\"this\.props\"|\(this\.props\)|=\s*(?:this\.)?props\s*[;,)]|\bthis\.props\s*\)", all_nc + "\n" + all_tp)
                decl = []
                for um in re.finditer(r"useProps\(\s*\{", c.ms):
                    ob = um.end() - 1
                    ce = match_close(c.ms, ob)
                    for key, off, _ in obj_keys(c.ms, c.nc, ob, ce):
                        decl.append((key, off))
                for um in re.finditer(r"(?:useProps\.static|propComputed)\(\s*[\"'](" + IDENT + r")[\"']", c.nc):
                    decl.append((um.group(1), um.start()))
                if not spread:
                    for key, off in decl:
                        if key in ("*", "slots"):
                            continue
                        kre = re.escape(key)
                        rx = re.compile(r"props\??\." + kre + r"\b|props\??\[[\"']" + kre + r"[\"']|\{[^}]*\b" + kre + r"\b[^}]*\}\s*=\s*(?:this\.)?props\b|propComputed\(\s*[\"']" + kre + r"[\"']|useProps\.static\(\s*[\"']" + kre + r"[\"']")
                        decl_hits = len(re.findall(r"propComputed\(\s*[\"']" + kre + r"[\"']|useProps\.static\(\s*[\"']" + kre + r"[\"']", c.nc))
                        body_reads = len(rx.findall(all_nc)) - decl_hits * 2 + len(rx.findall(all_tp))
                        if body_reads > 0:
                            continue
                        if len(re.findall(r"[\"']" + kre + r"[\"']", all_nc)) > decl_hits:
                            continue  # consumed by name through a hook, e.g. useForwardRefsToParent("messageRefs", ...)
                        acc = re.search(r"(?:\bthis\.)?(" + IDENT + r")\s*=\s*(?:useProps\.static|propComputed)\(\s*[\"']" + kre + r"[\"']", all_nc)
                        if acc:  # the prop is exposed through a member (signal/computed): count reads of that member
                            mem = acc.group(1)
                            if len(re.findall(r"\bthis\." + re.escape(mem) + r"\b", all_nc)) + len(re.findall(r"\bthis\." + re.escape(mem) + r"\b", all_tp)) - len(re.findall(r"\bthis\." + re.escape(mem) + r"\s*=(?!=)", all_nc)) > 0:
                                continue
                            if corpus.any_match(r"\.\s*" + re.escape(mem) + r"\b", exclude_files=own_files):
                                continue
                        read_elsewhere = corpus.any_match(r"props\??\." + kre + r"\b|\{[^}]*\b" + kre + r"\b[^}]*\}\s*=\s*(?:this\.)?props\b", exclude_files=own_files)
                        if read_elsewhere:
                            continue
                        elsewhere = corpus.count_word(key, exclude_files=own_files)
                        ln = line_of(info["src"], c.start + off)
                        emit("JS-08", c, ln, "high" if elsewhere == 0 else "medium",
                             f"prop `{key}` is declared but never read by the class chain/templates" +
                             (" and the name occurs nowhere else" if elsewhere == 0 else f"; callers pass it ({elsewhere} other lines mention it) but nothing reads it"),
                             member=f"props.{key}", snippet=snip(ln))

            # ---- JS-10 unused useService / signal.ref members
            if "JS-10" in cats:
                all_nc = "\n".join(k.nc for k in chain)
                all_tp = "\n".join(m_ for t in tpls for m_ in tpl_reads(t, raw=True))
                cands = []
                for sm in re.finditer(r"\bthis\.(" + IDENT + r")\s*=\s*useService\(", c.ms):
                    cands.append((sm.group(1), sm.start(), "useService"))
                for sm in re.finditer(r"(?<![\w$.])(" + IDENT + r")[ \t]*=[ \t]*signal\.ref\(", c.top):
                    cands.append((sm.group(1), sm.start(), "signal.ref"))
                for sm in re.finditer(r"\bthis\.(" + IDENT + r")\s*=\s*signal\.ref\(", c.ms):
                    cands.append((sm.group(1), sm.start(), "signal.ref"))
                for name, off, kind in cands:
                    uses = len(re.findall(r"\bthis\." + re.escape(name) + r"\b", all_nc)) + len(re.findall(r"\bthis\." + re.escape(name) + r"\b", all_tp))
                    decl_this = len(re.findall(r"\bthis\." + re.escape(name) + r"\s*=\s*(?:useService|signal\.ref)\(", all_nc))
                    if kind == "signal.ref" and re.search(r"[\"']" + re.escape(name) + r"[\"']", all_tp):
                        continue
                    if uses - decl_this > 0:
                        continue
                    if corpus.any_match(r"\.\s*" + re.escape(name) + r"\b(?!\s*=\s*(?:useService|signal\.ref))", exclude_files=own_files) and corpus.count_word(name, exclude_files=own_files) > 0:
                        continue
                    ln = line_of(info["src"], c.start + off)
                    emit("JS-10", c, ln, "medium",
                         f"`{name}` ({kind}) is never read in the class chain or its templates and no other file mentions `{name}`",
                         member=name, snippet=snip(ln))

            # ---- JS-13 / JS-09 on static components
            cm = re.search(r"static\s+components\s*=\s*\{", c.ms)
            if cm and ("JS-13" in cats or "JS-09" in cats):
                ob = cm.end() - 1
                ce = match_close(c.ms, ob)
                keys = obj_keys(c.ms, c.nc, ob, ce)
                used = set()
                dyn_comp = False
                for t in tpls:
                    used |= t["comps"]
                    dyn_comp = dyn_comp or t["dyn_comp"]
                has_spread = "..." in c.top[ob:ce + 1] if False else bool(re.search(r"\.\.\.", c.ms[ob:ce + 1]))
                body_wo = c.nc[:ob] + " " * (ce - ob + 1) + c.nc[ce + 1:]
                if "JS-13" in cats and not dyn_comp:
                    for key, off, val in keys:
                        if key in used or re.search(r"(?<![\w$])" + re.escape(key) + r"(?![\w$])", body_wo) or re.search(r"[\"'`]" + re.escape(key) + r"[\"'`]|\b" + re.escape(key) + r"\b", "\n".join(m_ for t in tpls for m_ in tpl_reads(t, raw=True))):
                            continue
                        if not (c.template and tpls):
                            continue
                        ln = line_of(info["src"], c.start + off)
                        emit("JS-13", c, ln, "medium",
                             f"`{key}` in static components is never rendered (`<{key}`/t-component) by template {c.template} chain" + ("; class spreads parent components" if has_spread else ""),
                             member=f"components.{key}", snippet=snip(ln))
                if "JS-09" in cats and known:
                    cmap = {k: v for k, _, v in keys}
                    if not has_spread or True:
                        for t in tpls:
                            if not os.path.abspath(t["file"]).startswith(addon + os.sep):
                                continue
                            for tag, ln, attrs in t["passes"]:
                                cname = cmap.get(tag) or (tag if tag in dict.fromkeys(k for k, _, _ in keys) else None)
                                if not cname or any(a.startswith("t-props") for a in attrs) or "t-component" in attrs:
                                    continue
                                child = corpus.find_class(cname, info)
                                if child is None:
                                    continue
                                cchain, cknown = corpus.chain(child)
                                if not cknown:
                                    continue
                                declared, ok = set(), True
                                for k in cchain:
                                    found = False
                                    for um in re.finditer(r"useProps\(\s*(\{)?", k.ms):
                                        found = True
                                        if not um.group(1):
                                            ok = False
                                            continue
                                        ob2 = um.end() - 1
                                        ce2 = match_close(k.ms, ob2)
                                        if re.search(r"\.\.\.", k.ms[ob2:ce2 + 1]):
                                            ok = False
                                        declared |= {kk for kk, _, _ in obj_keys(k.ms, k.nc, ob2, ce2)}
                                    for um in re.finditer(r"(?:useProps\.static|propComputed)\(\s*[\"'](" + IDENT + r")[\"']", k.nc):
                                        declared.add(um.group(1))
                                        found = True
                                    if re.search(r"static\s+props(Schema)?\b", k.ms):
                                        ok = False
                                    # custom prop-declaring hooks (usePropsPlus, propStatic, ...) hide declarations from us
                                    if any(n_ not in ("useProps", "propComputed") for n_ in re.findall(r"\b(\w*[pP]rops\w*)\s*[.(]", k.ms)
                                           if n_ not in ("props", "defaultProps", "extractProps", "computeProps", "getProps")) :
                                        ok = False
                                    if not found and k is child and not re.search(r"\bsetup\b", k.ms):
                                        pass
                                if not ok or not any(re.search(r"useProps|propComputed", k.ms) for k in cchain) or "*" in declared:
                                    continue
                                for a in attrs:
                                    base = re.sub(r"\.(bind|translate|alike|stop|prevent|capture|once|synthetic)\b.*$", "", a)
                                    if a.startswith("t-") or base in SKIP_ATTRS or base in declared or base.startswith("xmlns") or base == "slots":
                                        continue
                                    elsewhere = corpus.count_word(base, exclude_files={os.path.abspath(t["file"])})
                                    emit("JS-09", t["file"] if False else c, ln, "high" if elsewhere == 0 else "medium",
                                         f"`<{tag} {a}=...>` passes `{base}` but {child.name} (useProps in {os.path.relpath(child.file)}) does not declare it"
                                         + (" and the name appears nowhere else" if elsewhere == 0 else ""),
                                         member=f"<{tag}>.{base}", snippet=f"{os.path.relpath(t['file'])}:{ln}")
                                    findings[-1]["file"] = t["file"]
    return findings, skipped, corpus


_tpl_cache = {}


def tpl_reads(t, raw=False):
    """Strings to regex against for template reads: attribute values were already reduced to this.X refs; rebuild
    a pseudo-text from the file slice (cached) so patterns like `this.state.k` work."""
    key = (t["file"], t["line"])
    if key not in _tpl_cache:
        try:
            txt = open(t["file"], encoding="utf-8", errors="replace").read().split("\n")
        except OSError:
            txt = []
        # slice from template start to next t-name/t-inherit start in the same file (approximation, enough for regexes)
        start = t["line"] - 1
        end = len(txt)
        for i in range(start + 1, len(txt)):
            if re.search(r"<\s*[\w:-]+[^>]*\b(t-name|t-inherit)\s*=", txt[i]) and not txt[i].lstrip().startswith("<!--"):
                end = i
                break
        _tpl_cache[key] = "\n".join(txt[start:end])
    return [_tpl_cache[key]]


def default_roots(addon):
    addon = os.path.abspath(addon)
    roots = [os.path.dirname(addon)]
    env = os.environ.get("ODOO_ADDONS_PATH", "")
    roots += [p for p in env.split(os.pathsep) if p]
    d = os.path.dirname(addon)
    for _ in range(4):
        for sub in ("odoo/addons", "addons", "enterprise", "../enterprise", "../odoo/addons"):
            p = os.path.normpath(os.path.join(d, sub))
            if os.path.isdir(p):
                roots.append(p)
        d = os.path.dirname(d)
    out = []
    for r in roots:
        if r not in out and os.path.isdir(r):
            out.append(r)
    return out


ALL = ["JS-07", "JS-08", "JS-09", "JS-10", "JS-11", "JS-13"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("addon")
    ap.add_argument("--roots", default="", help="comma-separated addon roots used to resolve imports/templates")
    ap.add_argument("--categories", default="")
    ap.add_argument("--min-confidence", default="low", choices=list(CONF))
    ap.add_argument("--jsonl", action="store_true")
    a = ap.parse_args()
    addon = os.path.abspath(a.addon)
    if not os.path.isdir(os.path.join(addon, "static", "src")):
        sys.exit(f"{addon}: no static/src")
    cats = {c.strip().upper() for c in a.categories.split(",") if c.strip()} or set(ALL)
    if cats - set(ALL):
        sys.exit(f"unsupported categories {sorted(cats - set(ALL))}; supported {ALL}")
    roots = [os.path.abspath(r) for r in a.roots.split(",") if r] or default_roots(addon)
    if addon not in roots and os.path.dirname(addon) not in roots:
        roots.insert(0, os.path.dirname(addon))
    findings, skipped, corpus = run(addon, roots, cats)
    findings = [f for f in findings if CONF[f["confidence"]] >= CONF[a.min_confidence]]
    findings.sort(key=lambda f: (f["file"], f["line"], f["id"]))
    if a.jsonl:
        for f in findings:
            print(json.dumps(f))
    else:
        json.dump(findings, sys.stdout, indent=1)
        print()
    print(f"[scan_owl_templates] roots={len(roots)} addons_indexed={len(corpus.addons)} rg={'yes' if corpus.rg else 'no (slow)'} "
          f"skipped_unknown_base={skipped['unknown_base']} templates_not_found={skipped['no_template']} bad_xml={len(corpus.bad_xml)}", file=sys.stderr)


if __name__ == "__main__":
    main()
