#!/usr/bin/env python3
"""Local (T0) obsolete-code scan for Odoo XML files. Stdlib only.

Usage:
    scan_xml_local.py <path-or-module> [--roots DIR ...] [--include-tests] [--style]

<path-or-module> is a file, a directory, or an addon name (looked up under --roots,
$ODOO_ADDONS_PATH (colon separated), the cwd and ./addons).

Prints a JSON list of findings on stdout:
    {id, file, line, element, snippet, confidence, note}
Parse errors go to stderr only. Findings are candidates: read references/categories_xml.md
(the Verify and false-positive notes of each ID) before reporting any of them.

IDs emitted (see references/categories_xml.md):
    XML-01 removal marker comment   XML-04 unused t-set (same template)
    XML-06 constant condition       XML-07 commented-out XML
    XML-08 empty wrapper            XML-10 duplicate id in one file
    XML-12 legacy syntax            XML-13 redundant forcecreate
"""
import argparse
import json
import os
import re
import sys
from xml.parsers import expat

SKIP_DIRS = {"i18n", "__pycache__", "node_modules", "doc", "docs", ".git", "migrations"}
TEST_DIRS = {"tests", "test"}


# --------------------------------------------------------------------------- parsing
class Node:
    __slots__ = ("tag", "attrs", "line", "kids", "parent", "text", "is_comment")

    def __init__(self, tag, attrs, line, parent, is_comment=False, text=""):
        self.tag, self.attrs, self.line, self.parent = tag, attrs, line, parent
        self.kids, self.text, self.is_comment = [], text, is_comment

    def elements(self):
        return [k for k in self.kids if not k.is_comment]

    def iter(self):
        yield self
        for k in self.kids:
            if not k.is_comment:
                yield from k.iter()

    def ancestors(self):
        p = self.parent
        while p is not None:
            yield p
            p = p.parent


def parse(path):
    """Return the root Node (a synthetic '#doc' node) or raise expat.ExpatError."""
    with open(path, "rb") as fh:
        data = fh.read()
    root = Node("#doc", {}, 0, None)
    cur = [root]
    p = expat.ParserCreate()
    p.buffer_text = True
    p.ordered_attributes = False
    try:
        p.UseForeignDTD(True)  # tolerate undefined entities such as &nbsp;
    except Exception:
        pass

    def start(tag, attrs):
        n = Node(tag, attrs, p.CurrentLineNumber, cur[-1])
        cur[-1].kids.append(n)
        cur.append(n)

    def end(tag):
        cur.pop()

    def char(txt):
        cur[-1].text += txt

    def comment(txt):
        cur[-1].kids.append(Node("#comment", {}, p.CurrentLineNumber, cur[-1], True, txt))

    p.StartElementHandler, p.EndElementHandler = start, end
    p.CharacterDataHandler, p.CommentHandler = char, comment
    p.DefaultHandler = lambda d: None
    p.Parse(data, True)
    return root


# --------------------------------------------------------------------------- helpers
def open_tag(n, limit=170):
    a = " ".join('%s="%s"' % (k, v.replace("\n", " ")) for k, v in n.attrs.items())
    s = "<%s%s%s>" % (n.tag, " " if a else "", a)
    return s if len(s) <= limit else s[: limit - 3] + "..."


def label(n):
    i = n.attrs.get("id") or n.attrs.get("t-name") or n.attrs.get("name") or ""
    return "%s%s" % (n.tag, "#" + i if i else "")


def find_module(path):
    d = os.path.dirname(os.path.abspath(path))
    while d != os.path.dirname(d):
        if os.path.exists(os.path.join(d, "__manifest__.py")):
            return os.path.basename(d)
        d = os.path.dirname(d)
    return None


def skip_path(path, include_tests):
    parts = path.split(os.sep)
    if any(p in SKIP_DIRS for p in parts):
        return True
    joined = "/" + "/".join(parts) + "/"
    if "/static/lib/" in joined or "/static/description/" in joined:
        return True
    if not include_tests and any(p in TEST_DIRS for p in parts):
        return True
    return False


def resolve_target(target, roots):
    if os.path.exists(target):
        return target
    cands = list(roots) + [p for p in os.environ.get("ODOO_ADDONS_PATH", "").split(":") if p]
    cands += [os.getcwd(), os.path.join(os.getcwd(), "addons")]
    for r in cands:
        p = os.path.join(r, target)
        if os.path.isdir(p):
            return p
    return None


def iter_xml(target, include_tests):
    if os.path.isfile(target):
        yield target
        return
    for dp, dn, fn in os.walk(target):
        dn[:] = sorted(d for d in dn if not skip_path(os.path.join(dp, d), include_tests))
        for f in sorted(fn):
            if f.endswith(".xml"):
                yield os.path.join(dp, f)


# --------------------------------------------------------------------------- checks
MARKERS = [
    # (regex, confidence, kind)
    (re.compile(r"(remove|delete|drop)\w*\s+(it\s+|this\s+)?(in|from|for)\s+(master|saas|v?\d+|next|the next)", re.I), "Medium", "removal"),
    (re.compile(r"\b(should|to|must|can|will)\s+be\s+(removed|deleted)\b|\b(to|should)\s+remove\s+(it|this)\b", re.I), "Medium", "removal"),
    (re.compile(r"\bTODO\b.{0,40}(master|remov|clean|delete|obsolete)", re.I), "Medium", "removal"),
    (re.compile(r"(no longer|not any ?more|anymore)\s+(used|needed|useful)|not used anymore|\bunused\b|\bobsolete\b|\bdeprecated\b", re.I), "Medium", "obsolete"),
    (re.compile(r"kept\s+(for|in|only)|for\s+(backward|backwards)\s+compat|for\s+compatibility|\blegacy\b", re.I), "Low", "kept-on-purpose"),
]


def next_element(c):
    sib = c.parent.kids
    i = sib.index(c)
    for k in sib[i + 1:]:
        if not k.is_comment:
            return k
    return None


def check_comments(root, rel, out):
    for n in root.iter():
        for c in n.kids:
            if not c.is_comment:
                continue
            txt = " ".join(c.text.split())
            nxt = next_element(c)
            tgt = open_tag(nxt, 120) if nxt is not None else ""
            # XML-07 first: a commented-out block is not a "marker"
            info = {}
            if is_commented_code(c.text, info):
                out.append(F("XML-07", rel, c.line, n.tag, txt[:200], info["conf"], info["note"]))
                continue
            for rx, conf, kind in MARKERS:
                if rx.search(txt):
                    note = {
                        "removal": "explicit removal marker; annotated element is the next sibling",
                        "obsolete": "comment declares obsolescence; verify nothing inherits/references the annotated element",
                        "kept-on-purpose": "author kept it on purpose (compat/xpath/upgrade); valid candidate only on master, after checking inheritors",
                    }[kind]
                    out.append(F("XML-01", rel, c.line, tgt or n.tag, txt[:200], conf, note))
                    break


DOC_WORDS = re.compile(r"\b(example|e\.g\.|for instance|usage|sample|syntax|documentation|see |note:|kept for|backward|compat|hook|xpath)\b", re.I)
TAGS_RX = re.compile(r"<\s*(record|field|xpath|t|template|button|div|span|group|page|menuitem|act_window|a|ul|li|p|form|list|kanban|search|filter|data|function|table|tr|td|label|i|h\d)\b")


def is_commented_code(text, info):
    if len(text.strip()) < 40 or not TAGS_RX.search(text):
        return False
    wrapped = "<r>%s</r>" % text
    ok = True
    try:
        p = expat.ParserCreate()
        try:
            p.UseForeignDTD(True)
        except Exception:
            pass
        p.DefaultHandler = lambda d: None
        p.Parse(wrapped, True)
    except expat.ExpatError:
        ok = False
    n_tags = len(TAGS_RX.findall(text))
    prose = bool(DOC_WORDS.search(text))
    if ok and n_tags >= 2 and not prose:
        info.update(conf="Medium", note="well-formed XML inside a comment; read it to exclude documentation/hook comments")
        return True
    if ok and n_tags >= 1 and not prose and len(text) > 80:
        info.update(conf="Low", note="single-element well-formed XML in a comment; likely disabled code, may be an example")
        return True
    if not ok and n_tags >= 2 and not prose:
        info.update(conf="Low", note="tag-like text in a comment, not well-formed (partial block); inspect manually")
        return True
    return False


TRUE_RX = re.compile(r"^\s*(True|true|1|1\s*==\s*1|not\s+(False|false|0))\s*$")
FALSE_RX = re.compile(r"^\s*(False|false|None|0|''|\"\"|1\s*==\s*0|not\s+(True|true|1))\s*$")
STRUCT_ONLY = {"field", "separator", "label", "newline", "widget"}  # leaf nodes: hidden on purpose far more often than dead


def check_constants(root, rel, out, hidden):
    for n in root.iter():
        a = n.attrs
        for attr in ("t-if", "t-elif"):
            v = a.get(attr)
            if v is None:
                continue
            if FALSE_RX.match(v):
                has_body = bool(n.elements()) or bool(n.text.strip())
                conf = "High" if has_body else "Medium"
                note = ("constant-false %s: body is never rendered" % attr if has_body
                        else "constant-false %s on an empty element: hook anchor or slot suppression; check inheritors/xpaths" % attr)
                if has_body and any(c.is_comment for c in n.parent.kids if c.line < n.line and n.line - c.line < 3):
                    conf, note = "Low", note + " (a comment precedes it: possibly intentional suppression)"
                out.append(F("XML-06", rel, n.line, label(n), open_tag(n), conf, note))
            elif TRUE_RX.match(v):
                out.append(F("XML-06", rel, n.line, label(n), open_tag(n), "Medium",
                             "constant-true %s: condition is redundant (unwrap or drop the attribute)" % attr))
        for attr in ("invisible", "column_invisible"):
            v = a.get(attr)
            if v is None:
                continue
            if TRUE_RX.match(v):
                kids = bool(n.elements())
                if n.tag in STRUCT_ONLY | {"filter"} and not kids:
                    if not hidden:
                        continue
                    conf = "Low"
                    note = "unconditionally hidden %s: may be loaded for JS/onchange/xpath; see XML-17 consumer check" % n.tag
                elif kids:
                    conf = "Medium"
                    note = "unconditionally hidden container with content: whole block never visible"
                else:
                    conf = "Low"
                    note = "unconditionally hidden empty element: probably an xpath hook"
                out.append(F("XML-06", rel, n.line, label(n), open_tag(n), conf, note))
            elif FALSE_RX.match(v):
                out.append(F("XML-06", rel, n.line, label(n), open_tag(n), "Medium",
                             "%s is constant false: attribute is a no-op" % attr))


def check_empty(root, rel, out, style):
    for n in root.iter():
        if n.tag in ("data", "odoo", "openerp"):
            has_comment = any(c.is_comment for c in n.kids)
            if not n.elements():
                out.append(F("XML-08", rel, n.line, n.tag, open_tag(n),
                             "Low" if has_comment else "Medium",
                             "empty <%s> wrapper%s" % (n.tag, " (contains only comments)" if has_comment else "")))
            elif style and n.tag == "data" and not n.attrs and n.parent is not None and n.parent.tag in ("odoo", "openerp"):
                out.append(F("XML-08", rel, n.line, "data", open_tag(n), "Low",
                             "redundant <data> directly under <odoo> (style only; no behaviour change)"))
        elif n.tag == "t" and not n.attrs and not n.elements() and n.text == "" and not n.kids:
            kept = any(c.is_comment and re.search(r"kept|backward|compat|placeholder|hook", c.text, re.I)
                       for a in [n] + list(n.ancestors())[:4] for c in a.kids)
            out.append(F("XML-08", rel, n.line, "t", "<t/>", "Low" if kept else "Medium",
                         "empty <t/> without directives renders nothing" +
                         ("; a nearby comment says it is kept on purpose" if kept else "")))


def check_legacy(root, rel, out):
    for n in root.iter():
        a = n.attrs
        tag0 = n.tag[:1]
        if "t-esc" in a:
            out.append(F("XML-12", rel, n.line, label(n), open_tag(n), "Medium", "t-esc: use t-out (version-gated; T3)"))
        if "t-raw" in a:
            out.append(F("XML-12", rel, n.line, label(n), open_tag(n), "Medium", "t-raw: use t-out with Markup (version-gated; T3)"))
        if "attrs" in a and tag0.islower() and a["attrs"].lstrip().startswith("{") and re.search(r"\[\s*\(?\s*['\"]", a["attrs"]):
            out.append(F("XML-12", rel, n.line, label(n), open_tag(n), "Medium", "attrs=: replaced by invisible/readonly/required expressions in 17+ (version-gated; T3)"))
        if "states" in a and n.tag == "button":
            out.append(F("XML-12", rel, n.line, label(n), open_tag(n), "Medium", "button states=: replaced by invisible expression in 17+ (version-gated; T3)"))
        if n.tag == "tree" and n.parent is not None and (
                n.parent.tag == "field" and n.parent.attrs.get("name") == "arch"
                or n.parent.tag in ("record", "odoo", "data")):
            out.append(F("XML-12", rel, n.line, "tree", open_tag(n), "Medium", "<tree> view root: renamed <list> in 18+ (version-gated; T3)"))
        if a.get("t-name") == "kanban-box" or (n.tag == "t" and a.get("t-name") == "kanban-box"):
            out.append(F("XML-12", rel, n.line, label(n), open_tag(n), "Medium", "kanban-box template: renamed card in 18+ (version-gated; T3)"))
        if n.tag == "field" and a.get("name") in ("view_mode", "type") and re.search(r"(^|,)\s*tree\s*(,|$)", n.text or ""):
            out.append(F("XML-12", rel, n.line, label(n), "%s ... %s" % (open_tag(n), n.text.strip()[:60]), "Medium",
                         "view_mode/type 'tree': renamed 'list' in 18+ (version-gated; T3)"))
        if re.search(r"(^|\s)oe_chatter(\s|$)", a.get("class", "")):
            out.append(F("XML-12", rel, n.line, label(n), open_tag(n), "Medium", "div.oe_chatter: replaced by <chatter/> in 18+ (version-gated; T3)"))


def check_forcecreate(root, rel, out, module):
    if not module:
        return
    for n in root.iter():
        if n.tag in ("record", "menuitem", "template") and n.attrs.get("forcecreate", "").lower() in ("1", "true"):
            rid = n.attrs.get("id", "")
            own = "." not in rid or rid.split(".", 1)[0] == module
            if own:
                out.append(F("XML-13", rel, n.line, label(n), open_tag(n), "High",
                             "forcecreate defaults to True for own-module ids (convert.py): attribute is redundant; "
                             "a foreign id would make it meaningful"))


def check_dup_ids(root, rel, out, module):
    """Same id twice in one file. Records that merely add different fields to an
    existing record (a common pattern) are not reported; only a repeated field
    (second definition overrides the first) or a repeated menuitem/template/act_window of the same tag."""
    seen = {}
    for n in root.iter():
        if n.tag in ("record", "menuitem", "template", "act_window") and n.attrs.get("id"):
            rid = n.attrs["id"]
            if module and rid.startswith(module + "."):
                rid = rid[len(module) + 1:]
            fields = {f.attrs.get("name") for f in n.elements() if f.tag == "field"}
            if rid in seen:
                prev_line, prev_fields, prev_tag = seen[rid]
                shared = sorted(x for x in (fields & prev_fields) if x)
                if (n.tag == prev_tag and n.tag != "record") or (n.tag == prev_tag == "record" and shared):
                    demo = "demo" in os.path.basename(rel).lower() or "/demo/" in rel
                    out.append(F("XML-10", rel, n.line, label(n), open_tag(n), "Low" if demo else "Medium",
                                 "id first defined at line %d of the same file; the last definition wins%s"
                                 % (prev_line, " (overridden fields: %s)" % ", ".join(shared[:5]) if shared else "")))
            else:
                seen[rid] = (n.line, fields, n.tag)


VAR_RX_CACHE = {}


def var_re(v):
    r = VAR_RX_CACHE.get(v)
    if r is None:
        r = VAR_RX_CACHE[v] = re.compile(r"(?<![\w.$])%s(?![\w$])" % re.escape(v))
    return r


def template_units(root):
    """Yield (name, node, inherited) for every QWeb/Owl template body."""
    for n in root.iter():
        if n.tag == "template":
            inh = bool(n.attrs.get("inherit_id")) or bool(n.attrs.get("t-inherit"))
            yield n.attrs.get("id") or "template", n, inh
        elif n.tag == "field" and n.attrs.get("name") == "arch" and n.attrs.get("type") == "xml" \
                and n.parent is not None and n.parent.tag == "record" and n.parent.attrs.get("model") == "ir.ui.view":
            inh = any(f.attrs.get("name") == "inherit_id" for f in n.parent.elements() if f.tag == "field")
            yield n.parent.attrs.get("id", "arch"), n, inh
        elif "t-name" in n.attrs:
            yield n.attrs["t-name"], n, bool(n.attrs.get("t-inherit"))


def all_text(n):
    """Attribute values (except t-set names) and text of the whole subtree."""
    parts = []
    for e in n.iter():
        for k, v in e.attrs.items():
            if k == "t-set":
                continue
            parts.append(v)
        parts.append(e.text)
    return "\n".join(parts)


def check_tset(root, rel, out):
    for name, unit, inherited in template_units(root):
        sets = [e for e in unit.iter() if "t-set" in e.attrs]
        if not sets:
            continue
        blob = all_text(unit)
        has_call = any(("t-call" in e.attrs or "t-snippet" in e.attrs or "t-snippet-call" in e.attrs)
                       for e in unit.iter())
        for e in sets:
            v = e.attrs["t-set"].strip()
            if not re.fullmatch(r"\w+", v):
                continue
            # a t-set inside a t-call body passes an argument to the callee
            if any("t-call" in a.attrs for a in e.ancestors()):
                continue
            if var_re(v).search(blob):
                continue
            if inherited:
                conf, why = "Low", "template inherits another one: the parent or a sibling extension may read it"
            elif has_call:
                conf, why = "Low", "template has t-call: the callee shares the caller scope and may read it"
            else:
                conf, why = "Medium", "no read in this template; still check for inheritors/layout readers (repo-wide token count)"
            out.append(F("XML-04", rel, e.line, label(e), open_tag(e), conf,
                         "t-set '%s' never read in template '%s'; %s" % (v, name, why)))


def F(id_, file, line, element, snippet, confidence, note):
    return {"id": id_, "file": file, "line": line, "element": element,
            "snippet": snippet, "confidence": confidence, "note": note}


def scan_file(path, rel, include_style, hidden=False):
    root = parse(path)
    module = find_module(path)
    out = []
    check_comments(root, rel, out)
    check_constants(root, rel, out, hidden)
    check_empty(root, rel, out, include_style)
    check_legacy(root, rel, out)
    check_forcecreate(root, rel, out, module)
    check_dup_ids(root, rel, out, module)
    check_tset(root, rel, out)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("target")
    ap.add_argument("--roots", nargs="*", default=[], help="addons dirs used to resolve a module name")
    ap.add_argument("--include-tests", action="store_true")
    ap.add_argument("--hidden", action="store_true", help="also report invisible=1 on leaf field/filter/separator nodes (noisy, Low)")
    ap.add_argument("--style", action="store_true", help="also report style-only findings (redundant <data> wrapper)")
    ns = ap.parse_args(argv)
    target = resolve_target(ns.target, ns.roots)
    if not target:
        sys.exit("cannot resolve %r as a path or module" % ns.target)
    findings, errors = [], 0
    for path in iter_xml(target, ns.include_tests):
        rel = os.path.relpath(path)
        try:
            findings += scan_file(path, rel, ns.style, ns.hidden)
        except (expat.ExpatError, OSError, ValueError, UnicodeError) as exc:
            errors += 1
            sys.stderr.write("skip %s: %s\n" % (rel, exc))
        except RecursionError:
            errors += 1
            sys.stderr.write("skip %s: too deeply nested\n" % rel)
    findings.sort(key=lambda f: (f["file"], f["line"], f["id"]))
    json.dump(findings, sys.stdout, indent=1)
    sys.stdout.write("\n")
    sys.stderr.write("%d findings, %d files skipped on error\n" % (len(findings), errors))


if __name__ == "__main__":
    main()
