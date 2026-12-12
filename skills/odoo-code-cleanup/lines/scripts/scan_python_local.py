#!/usr/bin/env python3
"""Tier-0 (file-local) obsolete-code scanner for Odoo Python. Stdlib only, Python 3.10+.

usage: scan_python_local.py <path-or-module> [--min-confidence low|medium|high]
                            [--categories PY-06,PY-08,...] [--include-tests] [--jsonl]

Finding: {id, file, line, end_line, method, snippet, confidence, note}.
Candidates only: every finding must still pass the Verify steps in
references/categories_python.md. Nothing here looks outside the file.
"""
import argparse
import ast
import builtins
import io
import json
import os
import re
import sys
import tokenize
import warnings

CONF = {"low": 0, "medium": 1, "high": 2}
SKIP_DIRS = {"__pycache__", "i18n", "doc", "docs", "node_modules", ".git", "_vendor", "static", "description"}
PURE_BAD = (ast.Call, ast.Await, ast.Yield, ast.YieldFrom, ast.NamedExpr)
MUT_METHODS = {"append", "add", "extend", "update", "insert", "discard", "remove", "clear",
               "setdefault", "appendleft", "extendleft"}
NOQA = re.compile(r"#\s*(noqa|pylint:\s*disable|pragma)", re.I)

ALL_IDS = ["PY-01", "PY-02", "PY-06", "PY-07", "PY-08", "PY-09", "PY-10", "PY-14", "PY-15",
           "PY-19", "PY-20", "PY-21", "PY-22", "PY-23"]


def resolve_target(arg):
    if os.path.exists(arg):
        return arg
    for base in (".", "addons", "odoo/addons", "enterprise", "../enterprise", "../odoo/addons", "community/addons"):
        p = os.path.join(base, arg)
        if os.path.isdir(p):
            return p
    sys.exit(f"cannot resolve path or module: {arg}")


def iter_files(root, include_tests):
    if os.path.isfile(root):
        yield root
        return
    for dp, dn, fn in os.walk(root):
        rel = os.path.relpath(dp, root).replace(os.sep, "/")
        keep = []
        for d in dn:
            if d in SKIP_DIRS:
                continue
            if d == "tests" and not include_tests:
                continue
            keep.append(d)
        dn[:] = sorted(keep)
        for f in sorted(fn):
            if not f.endswith(".py"):
                continue
            if not include_tests and f.startswith("test_"):
                continue
            yield os.path.join(dp, f)


# ---------------------------------------------------------------- helpers
def is_pure(node):
    return not any(isinstance(n, PURE_BAD) for n in ast.walk(node))


def pure_container_init(node):
    """RHS that is a fresh literal/container or an empty recordset: safe to drop."""
    if isinstance(node, (ast.Constant, ast.List, ast.Dict, ast.Set, ast.Tuple)):
        return is_pure(node)
    if isinstance(node, ast.Call):
        f = node.func
        if isinstance(f, ast.Name) and f.id in {"list", "dict", "set", "defaultdict", "OrderedDict", "Counter"}:
            return all(is_pure(a) or isinstance(a, ast.Lambda) for a in node.args)
        if isinstance(f, ast.Attribute) and f.attr in {"browse", "defaultdict"}:
            return True
    if isinstance(node, ast.Subscript):  # self.env['model']
        return isinstance(node.value, ast.Attribute) and node.value.attr == "env"
    return False


def is_collection_init(node):
    if isinstance(node, (ast.List, ast.Dict, ast.Set)):
        return True
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and \
        node.func.id in {"list", "dict", "set", "defaultdict", "OrderedDict", "Counter"}


def stmt_docstring(body):
    return body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant) \
        and isinstance(body[0].value.value, str)


def body_wo_doc(fn):
    b = list(fn.body)
    if stmt_docstring(b):
        b = b[1:]
    return b


def children_no_scope(node):
    """Yield descendants without entering nested function/lambda/class scopes."""
    for c in ast.iter_child_nodes(node):
        yield c
        if not isinstance(c, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            yield from children_no_scope(c)


class Scan:
    def __init__(self, path, cats, include_tests):
        self.path = path
        self.cats = cats
        self.out = []
        self.ranges = []  # (start, end, qualname)
        self.migr_ver = None
        parts = path.replace(os.sep, "/").split("/")
        if "migrations" in parts:  # <mod>/migrations/<ver>/x.py or upgrade/migrations/<mod>/<ver>/x.py
            for comp in parts[parts.index("migrations") + 1:-1]:
                m = re.fullmatch(r"(?:saas~)?(\d+)\.(\d+)\.\d+\.\d+", comp)
                if m:
                    self.migr_ver = (int(m.group(1)), int(m.group(2)))
                    break
            if self.migr_ver is None:
                self.in_migrations = True
        self.is_init = os.path.basename(path) == "__init__.py"
        self.in_migrations = getattr(self, "in_migrations", False)

    # -------------------------------------------------------------- emit
    def emit(self, id_, node_or_line, conf, note, method="", end=None):
        if id_ not in self.cats:
            return
        if isinstance(node_or_line, int):
            line = node_or_line
        else:
            line = node_or_line.lineno
            end = end or getattr(node_or_line, "end_lineno", None)
        end = end or line
        snippet = self.lines[line - 1].strip() if 0 < line <= len(self.lines) else ""
        if end > line:
            snippet += "  ..."
        self.out.append({"id": id_, "file": self.path, "line": line, "end_line": end,
                         "method": method or self.method_at(line), "snippet": snippet[:200],
                         "confidence": conf, "note": note})

    def method_at(self, line):
        best = ""
        bs = -1
        for s, e, q in self.ranges:
            if s <= line <= e and s >= bs:
                best, bs = q, s
        return best

    def lines_noqa(self, line):
        return any(0 < l <= len(self.lines) and bool(NOQA.search(self.lines[l - 1])) for l in (line, line - 1))

    # -------------------------------------------------------------- run
    def run(self):
        try:
            with open(self.path, "rb") as fh:
                raw = fh.read()
            src = raw.decode("utf-8", errors="replace")
        except OSError:
            return None
        self.src = src
        self.lines = src.splitlines()
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                tree = ast.parse(src, self.path)
        except (SyntaxError, ValueError, RecursionError):
            tree = None
        if tree is not None:
            self.collect_ranges(tree, [])
        if self.migr_ver is not None or self.in_migrations:
            if tree is not None and self.migr_ver is not None:
                self.version_gates(tree)  # migrations: PY-01 only (script bodies are historical)
            return self.out if tree is not None else None
        self.comments()
        if tree is None:
            return None
        self.tree = tree
        self.tree_checks(tree)
        return self.out

    def collect_ranges(self, node, stack):
        for c in ast.iter_child_nodes(node):
            if isinstance(c, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                q = ".".join(stack + [c.name])
                self.ranges.append((c.lineno, c.end_lineno or c.lineno, q))
                self.collect_ranges(c, stack + [c.name])
            else:
                self.collect_ranges(c, stack)

    # -------------------------------------------------------------- PY-01
    def version_gates(self, tree):
        def pv(s):
            nums = re.findall(r"\d+", s.replace("saas~", ""))
            return (int(nums[0]), int(nums[1])) if len(nums) >= 2 else None

        def gate(call):
            f = call.func
            nm = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
            if nm == "version_gte" and call.args and isinstance(call.args[0], ast.Constant) \
                    and isinstance(call.args[0].value, str):
                return pv(call.args[0].value)
            return None

        for n in ast.walk(tree):
            if isinstance(n, (ast.If, ast.IfExp, ast.While)):
                tests = [n.test]
                while tests:
                    t = tests.pop()
                    neg = False
                    if isinstance(t, ast.UnaryOp) and isinstance(t.op, ast.Not):
                        neg, t = True, t.operand
                    if isinstance(t, ast.BoolOp):
                        tests.extend(t.values)
                        continue
                    if isinstance(t, ast.Call):
                        v = gate(t)
                        if v is not None and v <= self.migr_ver:
                            s = "%d.%d" % self.migr_ver
                            if neg:
                                self.emit("PY-01", n, "high", f"`not version_gte` is always False in a {s} script: the guarded branch never runs")
                            else:
                                self.emit("PY-01", n, "high", f"version_gte({v[0]}.{v[1]}) is always True in a {s} migration script: drop the condition")

    # -------------------------------------------------------------- comments
    def comments(self):
        want = {"PY-02", "PY-14"} & set(self.cats)
        if not want:
            return
        comment_lines = {}
        try:
            for tok in tokenize.generate_tokens(io.StringIO(self.src).readline):
                if tok.type == tokenize.COMMENT:
                    comment_lines[tok.start[0]] = tok
        except (tokenize.TokenError, IndentationError, SyntaxError):
            pass
        if not comment_lines:  # tokenizer failed early: crude fallback
            for i, l in enumerate(self.lines, 1):
                if l.lstrip().startswith("#"):
                    comment_lines[i] = None
        whole = [ln for ln in sorted(comment_lines) if self.lines[ln - 1].lstrip().startswith("#")]
        # PY-02 markers
        if "PY-02" in self.cats:
            for ln in comment_lines:
                text = self.lines[ln - 1]
                c = text[text.index("#"):] if "#" in text else text
                if MARKER.search(c) and not NOQA.search(c):
                    strong = re.search(r"remove|clean|drop|delete", c, re.I) and re.search(r"master|v?\d{2}(\.\d)?|stable|deprecated|backward|retro", c, re.I)
                    self.emit("PY-02", ln, "medium" if strong else "low",
                              "removal/compat marker: compare the stated version with the current one, then find callers of the shim")
        # PY-14 blocks
        if "PY-14" in self.cats:
            i = 0
            while i < len(whole):
                j = i
                while j + 1 < len(whole) and whole[j + 1] == whole[j] + 1 and \
                        indent_of(self.lines[whole[j + 1] - 1]) == indent_of(self.lines[whole[i] - 1]):
                    j += 1
                blk = [self.lines[k - 1] for k in range(whole[i], whole[j] + 1)]
                self.check_commented_block(whole[i], whole[j], blk)
                i = j + 1

    def check_commented_block(self, start, end, blk):
        stripped = []
        for l in blk:
            m = re.match(r"^(\s*)#(?!#)( ?)(.*)$", l)
            if not m:
                return
            stripped.append(m.group(1) + m.group(3))
        first = blk[0].strip()
        if re.match(r"#\s*(!|-\*-|pylint|noqa|type:|pragma|flake8|isort|fmt:|region|endregion|Part of Odoo|Copyright|Licen|TODO|FIXME|NOTE|XXX|\[)", first, re.I):
            return
        if any(NOQA.search(l) for l in blk):
            return
        import textwrap
        txt = textwrap.dedent("\n".join(stripped))
        tree = None
        for cand in (txt, txt + "\n    pass"):
            try:
                tree = ast.parse(cand)
                break
            except (SyntaxError, ValueError):
                continue
        if tree is None:
            return
        stm = tree.body
        strong = (ast.Assign, ast.AugAssign, ast.Return, ast.If, ast.For, ast.While, ast.Raise, ast.With,
                  ast.FunctionDef, ast.Try, ast.Delete, ast.Import, ast.ImportFrom)
        # bare calls count only when dotted and written without a space before "(" (prose like "Brunei (BN)" parses as a call)
        ok = any(isinstance(s, strong) or (isinstance(s, ast.Expr) and isinstance(s.value, ast.Call)
                                            and isinstance(s.value.func, ast.Attribute)
                                            and not re.search(r"\w \(", txt))
                 for s in stm)
        if not ok:
            return
        # data/example snippets: literal-only assignments, `self = model(1, 2)`, bare literals
        def literal_only(v):
            try:
                ast.literal_eval(v)
                return True
            except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
                return False
        if all((isinstance(x, ast.Assign) and (literal_only(x.value) or any(isinstance(t, ast.Name) and t.id == "self" for t in x.targets)))
               or isinstance(x, ast.Expr) for x in stm):
            return
        n = end - start + 1
        has_flow = any(isinstance(s, (ast.If, ast.For, ast.While, ast.Return, ast.Try, ast.With, ast.FunctionDef)) for s in stm)
        # prose guard: a lone one-liner assignment/call is the typical false positive (examples in comments)
        if n == 1:
            conf = "low"
        elif n >= 3 or has_flow:
            conf = "medium"
        else:
            conf = "low"
        if n >= 3 and has_flow:
            conf = "high"
        self.emit("PY-14", start, conf,
                  f"{n}-line comment block parses as code: delete if it is old logic; keep if it is an example/doc snippet",
                  end=end)

    # -------------------------------------------------------------- tree
    def tree_checks(self, tree):
        c = self.cats
        if "PY-15" in c and not self.is_init:
            self.unused_imports(tree)
        self.visit_scopes(tree, [])
        self.class_stmts = {id(s) for n in ast.walk(tree) if isinstance(n, ast.ClassDef) for s in n.body}
        for n in ast.walk(tree):
            if "PY-06" in c:
                self.constant_cond(n)
            if "PY-07" in c:
                self.unreachable(n)
            if "PY-22" in c and isinstance(n, ast.Try):
                self.try_checks(n)
            if "PY-23" in c:
                self.identical(n)
            if "PY-20" in c:
                self.redundant_calls(n)
            if "PY-21" in c:
                self.noops(n)

    # ---- scopes (functions)
    def visit_scopes(self, node, stack):
        for ch in ast.iter_child_nodes(node):
            if isinstance(ch, ast.ClassDef):
                self.visit_scopes(ch, stack + [ch.name])
            elif isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef)):
                q = ".".join(stack + [ch.name])
                self.function_checks(ch, q)
                self.visit_scopes(ch, stack + [ch.name])
            else:
                self.visit_scopes(ch, stack)

    def function_checks(self, fn, q):
        c = self.cats
        if "PY-19" in c:
            self.pass_through(fn, q)
        if c & {"PY-08", "PY-09", "PY-10"}:
            self.locals_checks(fn, q)
        if "PY-20" in c:
            self.ensure_one_checks(fn, q)

    # ---- PY-19
    def pass_through(self, fn, q):
        body = body_wo_doc(fn)
        if len(body) != 1 or not isinstance(body[0], (ast.Return, ast.Expr)):
            return
        call = body[0].value
        if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == fn.name):
            return
        sup = call.func.value
        if not (isinstance(sup, ast.Call) and isinstance(sup.func, ast.Name) and sup.func.id == "super"):
            return
        if sup.args and not (len(sup.args) == 2 and all(isinstance(x, ast.Name) for x in sup.args)
                             and sup.args[1].id == "self"):
            return  # super(Cls, self.with_context(..)): not a plain pass-through
        decs = [ast.unparse(d) for d in fn.decorator_list]
        if any(d not in ("api.model",) for d in decs):
            return
        a = fn.args
        params = [x.arg for x in a.posonlyargs + a.args][1:]
        exp_pos = params
        got_pos, got_kw = [], {}
        star = None
        dstar = None
        for x in call.args:
            if isinstance(x, ast.Starred) and isinstance(x.value, ast.Name):
                star = x.value.id
            elif isinstance(x, ast.Name):
                got_pos.append(x.id)
            else:
                return
        for k in call.keywords:
            if k.arg is None and isinstance(k.value, ast.Name):
                dstar = k.value.id
            elif isinstance(k.value, ast.Name) and k.value.id == k.arg:
                got_kw[k.arg] = k.value.id
            else:
                return
        if star != (a.vararg.arg if a.vararg else None) or dstar != (a.kwarg.arg if a.kwarg else None):
            return
        kwonly = [x.arg for x in a.kwonlyargs]
        if got_pos != exp_pos[:len(got_pos)]:
            return
        rest = exp_pos[len(got_pos):]
        if set(rest) | set(kwonly) != set(got_kw):
            return
        if a.defaults or any(d is not None for d in a.kw_defaults):
            return  # a default may differ from the parent's: not provably redundant
        has_doc = stmt_docstring(fn.body)
        conf = "medium"
        note = "body only forwards to super() with the same arguments"
        if decs:
            note += "; @api.model kept"
        if has_doc:
            conf = "low"
            note += "; has a docstring (documentation anchor?)"
        if fn.name.startswith("__") or fn.name in ("_register_hook", "init"):
            conf = "low"
        self.emit("PY-19", fn, conf, note + "; check MRO-position/ordering intent and that no decorator is needed", method=q,
                  end=fn.end_lineno)

    # ---- PY-08/09/10
    def locals_checks(self, fn, q):
        # escape hatches that make name analysis unsound
        for n in ast.walk(fn):
            if isinstance(n, (ast.Global, ast.Nonlocal)):
                return
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("locals", "vars", "eval", "exec"):
                return
        argnames = {x.arg for x in fn.args.posonlyargs + fn.args.args + fn.args.kwonlyargs}
        if fn.args.vararg:
            argnames.add(fn.args.vararg.arg)
        if fn.args.kwarg:
            argnames.add(fn.args.kwarg.arg)
        stores = {}   # name -> [Assign/AugAssign nodes]
        nonread = set()  # id() of Name Load nodes that are not real reads (self-read in x = x | y)
        mut_recv = {}    # id() -> name: receivers of .append()/x[k]=v (only non-reads for plain collections)
        for n in children_no_scope(fn):
            if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
                t = n.targets[0].id
                stores.setdefault(t, []).append(n)
                for x in ast.walk(n.value):  # x = x | y : self-read
                    if isinstance(x, ast.Name) and x.id == t and isinstance(x.ctx, ast.Load):
                        nonread.add(id(x))
            elif isinstance(n, ast.AnnAssign) and n.value is not None and isinstance(n.target, ast.Name):
                stores.setdefault(n.target.id, []).append(n)
            elif isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Name):
                stores.setdefault(n.target.id, []).append(n)
            elif isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Attribute) \
                    and n.value.func.attr in MUT_METHODS and isinstance(n.value.func.value, ast.Name):
                mut_recv[id(n.value.func.value)] = n.value.func.value.id
            elif isinstance(n, (ast.Assign, ast.AugAssign)):
                tg = n.targets if isinstance(n, ast.Assign) else [n.target]
                for t in tg:
                    if isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name):
                        mut_recv[id(t.value)] = t.value.id
        coll = {nm for nm, sts in stores.items()
                if all(isinstance(x, ast.Assign) and is_collection_init(x.value) for x in sts)}
        nonread |= {i for i, nm in mut_recv.items() if nm in coll}
        loads = {}
        all_loads = {}
        for n in ast.walk(fn):
            if isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Store):
                all_loads.setdefault(n.id, []).append(n.lineno)
                if id(n) not in nonread:
                    loads.setdefault(n.id, []).append(n.lineno)
            elif isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Name):
                all_loads.setdefault(n.target.id, []).append(n.lineno)  # x |= y mutates in place
        if "PY-08" in self.cats:
            for name, sts in stores.items():
                if name in argnames or name.startswith("_") or name in ("self", "cls") or name in loads:
                    continue
                if any(self.lines_noqa(s.lineno) for s in sts):
                    continue
                plain = [s for s in sts if not isinstance(s, ast.AugAssign)]
                if not plain:
                    continue
                mutated = any(i in nonread and nm == name for i, nm in mut_recv.items()) \
                    or any(isinstance(s, ast.AugAssign) for s in sts)
                rhs_all = [s.value for s in plain]
                if mutated and not all(pure_container_init(v) for v in rhs_all):
                    continue  # mutated object may alias something shared (x = res['k']; x.append(..))
                if all(is_pure(v) for v in rhs_all):
                    conf, why = "high", "pure right-hand side"
                else:
                    conf, why = "medium", "right-hand side has calls: keep them if they have side effects or can raise"
                kind = "write-only accumulator" if mutated else "assigned but never read"
                first = min(sts, key=lambda s: s.lineno)
                self.emit("PY-08", first, conf, f"local `{name}` {kind} ({why})", method=q,
                          end=max(getattr(s, "end_lineno", s.lineno) for s in sts))
        if "PY-09" in self.cats:
            self.dead_stores(fn, q, argnames)
        if "PY-10" in self.cats:
            for n in children_no_scope(fn):
                if isinstance(n, (ast.For, ast.AsyncFor)) and isinstance(n.target, ast.Name):
                    t = n.target.id
                    if t.startswith("_") or self.lines_noqa(n.lineno):
                        continue
                    if any(l >= n.lineno for l in all_loads.get(t, [])):
                        continue
                    rng = isinstance(n.iter, ast.Call) and getattr(n.iter.func, "id", "") == "range"
                    self.emit("PY-10", n, "low" if rng else "medium",
                              f"loop variable `{t}` never used: rename `_` or use the iteration count/`range`; keep if the loop only repeats/forces evaluation",
                              method=q, end=n.lineno)

    def dead_stores(self, fn, q, argnames):
        for blk in blocks(fn):
            for a, b in zip(blk, blk[1:]):
                if isinstance(a, ast.Assign) and isinstance(b, ast.Assign) and len(a.targets) == 1 == len(b.targets) \
                        and isinstance(a.targets[0], ast.Name) and isinstance(b.targets[0], ast.Name) \
                        and a.targets[0].id == b.targets[0].id and is_pure(a.value) \
                        and not any(isinstance(x, ast.Name) and x.id == a.targets[0].id for x in ast.walk(b.value)) \
                        and a.targets[0].id not in argnames and not a.targets[0].id.startswith("_"):
                    self.emit("PY-09", a, "medium",
                              f"`{a.targets[0].id}` is overwritten at line {b.lineno} before any read", method=q,
                              end=a.end_lineno)

    # ---- PY-06
    def constant_cond(self, n):
        if isinstance(n, (ast.If, ast.While, ast.IfExp)):
            t = n.test
            if isinstance(t, ast.Constant):
                if isinstance(n, ast.While) and t.value:
                    return
                if isinstance(t.value, bool) or t.value is None or isinstance(t.value, (int, str)):
                    self.emit("PY-06", n, "high", f"condition is the constant {t.value!r}: one branch is dead")
            elif isinstance(t, ast.Tuple) and t.elts:
                self.emit("PY-06", n, "high", "non-empty tuple as condition is always True (missing comparison?)")
            elif isinstance(t, ast.UnaryOp) and isinstance(t.op, ast.Not) and isinstance(t.operand, ast.Constant):
                self.emit("PY-06", n, "high", f"`not {t.operand.value!r}` is constant")
        elif isinstance(n, ast.Assert) and isinstance(n.test, ast.Tuple) and n.test.elts:
            self.emit("PY-06", n, "high", "assert on a non-empty tuple is always True")
        elif isinstance(n, ast.BoolOp):
            idiom = isinstance(n.values[0], ast.Call) and isinstance(n.values[0].func, ast.Attribute) \
                and n.values[0].func.attr in MUT_METHODS
            for v in n.values[1:] if idiom else n.values:
                if isinstance(v, ast.Constant) and ((isinstance(n.op, ast.Or) and v.value is True) or
                                                    (isinstance(n.op, ast.And) and v.value is False)):
                    if idiom:
                        break
                    self.emit("PY-06", n, "medium",
                              f"`{'or True' if isinstance(n.op, ast.Or) else 'and False'}` makes the expression constant; check how the result is used")
                    break
        elif isinstance(n, ast.Compare) and len(n.ops) == 1 and isinstance(n.ops[0], (ast.Is, ast.IsNot)) \
                and isinstance(n.comparators[0], ast.Constant) and isinstance(n.comparators[0].value, (int, str)) \
                and not isinstance(n.comparators[0].value, bool):
            self.emit("PY-06", n, "medium", "`is` against a literal: always compares identity (use ==)")

    # ---- PY-07
    def unreachable(self, n):
        for attr in ("body", "orelse", "finalbody"):
            b = getattr(n, attr, None)
            if not (isinstance(b, list) and b and isinstance(b[0], ast.stmt)):
                continue
            for i, s in enumerate(b[:-1]):
                if terminal(s):
                    nxt = b[i + 1:]
                    if all(isinstance(x, ast.Pass) or (isinstance(x, ast.Expr) and isinstance(x.value, ast.Constant)) for x in nxt):
                        break
                    self.emit("PY-07", nxt[0], "high", "statement after return/raise/continue/break can never run",
                              end=nxt[-1].end_lineno)
                    break

    # ---- PY-22
    def try_checks(self, n):
        seen = []
        for h in n.handlers:
            names = []
            if h.type is not None:
                for e in (h.type.elts if isinstance(h.type, ast.Tuple) else [h.type]):
                    names.append(ast.unparse(e))
            # handler shadowed by an earlier builtin superclass handler
            for nm in names:
                cls = getattr(builtins, nm, None)
                if isinstance(cls, type) and issubclass(cls, BaseException):
                    for p in seen:
                        pc = getattr(builtins, p, None)
                        if isinstance(pc, type) and issubclass(cls, pc):
                            self.emit("PY-22", h, "high", f"`except {nm}` is unreachable: earlier `except {p}` already catches it")
            if h.type is None and h is not n.handlers[-1]:
                pass  # syntax error in py3, ignore
            seen.extend(names)
            body = h.body
            if len(body) == 1 and isinstance(body[0], ast.Raise) and body[0].exc is None and len(n.handlers) == 1 \
                    and not n.orelse and not n.finalbody:
                self.emit("PY-22", n, "high", "`except ...: raise` only: the try/except changes nothing")
            if all(isinstance(x, ast.Pass) or (isinstance(x, ast.Expr) and isinstance(x.value, ast.Constant)) for x in body) \
                    and not any("#" in self.lines[k - 1] for k in range(h.lineno, (h.end_lineno or h.lineno) + 1)):
                broad = h.type is None or names in (["Exception"], ["BaseException"])
                self.emit("PY-22", h, "medium" if broad else "low",
                          ("bare/broad " if broad else "") + "`except ...: pass` swallows errors: not obsolete by itself; "
                          "report only if the guarded call can no longer raise")
        # handlers for errors the single statement cannot raise
        if len(n.body) == 1:
            s = n.body[0]
            src = ast.unparse(s)
            nm = " ".join(ast.unparse(h.type) if h.type else "" for h in n.handlers)
            if "KeyError" in nm and ".get(" in src and "[" not in src and not isinstance(s, (ast.For, ast.While)):
                self.emit("PY-22", n, "low", "KeyError handler around a `.get()` only")
            if "ZeroDivisionError" in nm and not any(isinstance(x, (ast.BinOp, ast.Call)) and (not isinstance(x, ast.BinOp) or isinstance(x.op, (ast.Div, ast.FloorDiv, ast.Mod))) for x in ast.walk(s)):
                self.emit("PY-22", n, "medium", "ZeroDivisionError handler but the statement has no division/call")
            if "AttributeError" in nm and isinstance(s, ast.Assign) and isinstance(s.value, ast.Name):
                self.emit("PY-22", n, "medium", "AttributeError handler around a plain name assignment")

    # ---- PY-23
    def identical(self, n):
        if isinstance(n, ast.If) and n.orelse:
            if [ast.dump(x) for x in n.body] == [ast.dump(x) for x in n.orelse]:
                self.emit("PY-23", n, "high", "if and else bodies are identical: the condition is irrelevant", end=n.end_lineno)
        elif isinstance(n, ast.IfExp) and ast.dump(n.body) == ast.dump(n.orelse):
            self.emit("PY-23", n, "high", "both arms of the conditional expression are identical")

    # ---- PY-20
    def redundant_calls(self, n):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
            a = n.func
            inner = a.value
            if a.attr == "sudo" and isinstance(inner, ast.Call) and isinstance(inner.func, ast.Attribute) \
                    and inner.func.attr == "sudo" and not n.args and not inner.args and not n.keywords:
                self.emit("PY-20", n, "high", "`.sudo().sudo()`: second call is redundant")
            elif a.attr == "with_context" and not n.args and not n.keywords:
                self.emit("PY-20", n, "medium", "`.with_context()` with no arguments (only detaches nothing); check it is not used to reset the cache on purpose")
            elif a.attr == "mapped" and isinstance(inner, ast.Call) and isinstance(inner.func, ast.Attribute) \
                    and inner.func.attr == "mapped" and len(n.args) == 1 and len(inner.args) == 1 \
                    and all(isinstance(x, ast.Constant) and isinstance(x.value, str) for x in n.args + inner.args):
                self.emit("PY-20", n, "low", "`.mapped('a').mapped('b')` equals `.mapped('a.b')` (style; ordering/dedup identical for relational chains)")
            elif a.attr == "filtered" and n.args and isinstance(n.args[0], ast.Lambda):
                lam = n.args[0]
                b = lam.body
                if (isinstance(b, ast.Constant) and b.value is True) or \
                        (isinstance(b, ast.Name) and lam.args.args and b.id == lam.args.args[0].arg):
                    self.emit("PY-20", n, "medium", "`filtered(lambda r: True/r)` keeps (almost) everything: drop it unless it removes falsy records on purpose")

    def ensure_one_checks(self, fn, q):
        ens = [s for s in children_no_scope(fn)
               if isinstance(s, ast.Expr) and ast.unparse(s.value) == "self.ensure_one()"]
        if len(ens) > 1:
            self.emit("PY-20", ens[1], "high", "second `self.ensure_one()` in the same method", method=q)
        elif ens:
            for s in fn.body:
                if isinstance(s, ast.For) and ast.unparse(s.iter) == "self":
                    self.emit("PY-20", ens[0], "low",
                              "`ensure_one()` and `for rec in self`: contradictory; ensure_one is often a documented precondition", method=q)
                    break

    # ---- PY-21
    def noops(self, n):
        if isinstance(n, ast.Assign) and len(n.targets) == 1:
            t, v = n.targets[0], n.value
            if isinstance(t, ast.Name) and isinstance(v, ast.Name) and t.id == v.id and id(n) not in self.class_stmts:
                self.emit("PY-21", n, "high", f"`{t.id} = {t.id}` is a no-op")
        for attr in ("body", "orelse", "finalbody"):
            b = getattr(n, attr, None)
            if not (isinstance(b, list) and b and isinstance(b[0], ast.stmt)):
                continue
            for i, s in enumerate(b):
                if isinstance(s, ast.Pass) and len([x for x in b if not (isinstance(x, ast.Expr) and isinstance(x.value, ast.Constant))]) > 1:
                    self.emit("PY-21", s, "medium", "`pass` in a block that has other statements")
                elif isinstance(s, ast.Expr) and isinstance(s.value, (ast.Compare, ast.Name)) \
                        and not isinstance(n, ast.ClassDef):
                    self.emit("PY-21", s, "medium", "expression statement has no effect (missing assignment or `assert`?)")

    # ---- PY-15
    def unused_imports(self, tree):
        imported = {}
        for n in tree.body:
            if isinstance(n, ast.Import):
                for a in n.names:
                    imported[(a.asname or a.name).split(".")[0]] = (n, a.name, False)
            elif isinstance(n, ast.ImportFrom):
                if n.module == "__future__":
                    continue
                for a in n.names:
                    if a.name == "*":
                        continue
                    imported[a.asname or a.name] = (n, (n.module or "") + "." + a.name, bool(n.level) or (n.module or "").startswith("odoo.addons"))
        if not imported:
            return
        used = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Name):
                used.add(n.id)
        exports = set()
        for n in tree.body:
            if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__" for t in n.targets):
                for x in ast.walk(n.value):
                    if isinstance(x, ast.Constant) and isinstance(x.value, str):
                        exports.add(x.value)
        # string annotations / type comments
        strings = " ".join(x.value for x in ast.walk(tree) if isinstance(x, ast.Constant) and isinstance(x.value, str) and len(x.value) < 200)
        for name, (node, full, reexp) in imported.items():
            if name in used or name in exports or self.lines_noqa(node.lineno):
                continue
            if name == "*" or name.startswith("_") and name != "_":
                continue
            if re.search(r"\b" + re.escape(name) + r"\b", strings) and name != "_":
                continue
            conf = "medium" if reexp else "high"
            note = f"`{name}` imported from {full.rsplit('.', 1)[0] or full} is never used in this file"
            if reexp:
                note += "; may be re-exported to other modules (grep `from ...{this module} import {name}`)"
            self.emit("PY-15", node, conf, note, method="<module>", end=getattr(node, "end_lineno", node.lineno))


MARKER = re.compile(
    r"\b(todo|fixme|xxx)\b.*\b(remove|drop|delete)\b|"
    r"\b(remove|drop|delete|clean)\s+(me|this|it)?\s*(in|when|after|once|on)\s+(master|stable|v?\d|saas)|"
    r"\b(will|to|should)\s+be\s+(removed|dropped|deleted)\s+(in|when|after|once)\b|"
    r"\bclean\s+me\b|\bremove\s+me\b|retro-?\s?compat|backward[s]?[ -]compat|"
    r"compat(ibility)?\s+(shim|alias|layer)|kept\s+for\s+(compat|backward|retro)", re.I)


def indent_of(line):
    return len(line) - len(line.lstrip())


def terminal(s):
    if isinstance(s, (ast.Return, ast.Raise, ast.Continue, ast.Break)):
        return True
    if isinstance(s, ast.If) and s.orelse:
        return bool(s.body) and bool(s.orelse) and terminal(s.body[-1]) and terminal(s.orelse[-1])
    return False


def blocks(fn):
    for n in [fn] + list(children_no_scope(fn)):
        for attr in ("body", "orelse", "finalbody"):
            b = getattr(n, attr, None)
            if isinstance(b, list) and b and isinstance(b[0], ast.stmt):
                yield b


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target")
    ap.add_argument("--min-confidence", default="low", choices=list(CONF))
    ap.add_argument("--categories", default="", help="comma list, e.g. PY-08,PY-14 (default: all T0)")
    ap.add_argument("--include-tests", action="store_true")
    ap.add_argument("--jsonl", action="store_true", help="one JSON object per line instead of an array")
    a = ap.parse_args()
    cats = {c.strip().upper() for c in a.categories.split(",") if c.strip()} or set(ALL_IDS)
    bad = cats - set(ALL_IDS)
    if bad:
        sys.exit(f"unknown/non-T0 categories: {sorted(bad)}; scanner supports {ALL_IDS}")
    root = resolve_target(a.target)
    findings, skipped = [], []
    for f in iter_files(root, a.include_tests):
        s = Scan(f, cats, a.include_tests)
        try:
            res = s.run()
        except RecursionError:
            res = None
        if res is None:
            skipped.append(f)
        findings.extend(s.out)
    th = CONF[a.min_confidence]
    findings = [x for x in findings if CONF[x["confidence"]] >= th]
    findings.sort(key=lambda x: (x["file"], x["line"], x["id"]))
    if a.jsonl:
        for x in findings:
            print(json.dumps(x))
    else:
        json.dump(findings, sys.stdout, indent=1)
        print()
    if skipped:
        print(f"[scan_python_local] {len(skipped)} file(s) unparsable/unreadable (partial results): "
              + ", ".join(skipped[:5]) + (" ..." if len(skipped) > 5 else ""), file=sys.stderr)


if __name__ == "__main__":
    main()
