---
name: odoo-senior-dev
description: >-
  Senior Odoo developer habits for implementing, fixing, optimizing and
  reporting: prove it with a fresh command before saying done, fixed or
  passing; write the regression test first and prove it fails when the fix
  is reverted; check invariants and idempotence over edge values; check
  every review or security finding for false positives before reporting it;
  measure before optimizing (assertQueryCount, --log-sql, the Odoo
  profiler) and fix ORM N+1, prefetch, _read_group and heavy computes;
  record design decisions in the commit body, PR or task; check what changed
  between 17.0 and master before writing an API. Use whenever you
  implement or fix something in an Odoo addon, are about to say a change
  works, write or fix a test, judge whether a finding is real, or look at
  why Odoo code is slow, even if the user does not ask for verification,
  tests or profiling.
---

# Odoo senior dev

Habits that cut across writing, testing, reviewing and reporting. This
skill owns *when to prove* and *how*. The rules themselves live in the
kit; point to them, do not restate them:

| Topic | Owner |
| --- | --- |
| Coding rules, performance rules, test structure | `odoo-guidelines` (`guidelines/performance.md`, `guidelines/tests.md`) |
| Whether to test and at which level | `odoo-test-guideline`; changed-test check: `odoo-test-check`; merging and removing tests: `odoo-test-pruning` |
| House-rule review / design review | `odoo-review` / `odoo-review-plus` |
| Security rules | `odoo-security` |
| Commit message, branch, PR | `odoo-git` |
| What changed between 17.0, 18.0, 19.0 and master (ORM, views, Owl, crons) | `references/version-deltas.md`: read it before writing an API for a branch |
| Raw SQL cache, row locks, cron batching | `references/profiling.md` ("Raw SQL, locking and crons") |
| Real-world examples (industry, its vocabulary, one business case) for briefs, tests, testing descriptions, repro steps | `references/business-examples.md` |

## 1. Prove it before you say it

1. Before writing "done", "fixed", "passing" or "works", run the command
   that proves it in this turn, read the output and quote the result line.
   Not run: say "not run". "Should work" is not a status.
2. Claim and its evidence:

   | Claim | Evidence |
   | --- | --- |
   | Tests pass | `--test-tags` summary `0 failed, 0 error(s) of N tests` with N > 0 and your test's name in the log (0 tests means a silent skip) |
   | Module loads | `-u <module> --stop-after-init`, no ERROR or Traceback |
   | Bug fixed | the reported steps replayed: shell script, tour, or a browser replay |
   | Regression test is valid | the revert check, section 2 |
   | Lint clean | a linter run on the changed lines only, and its findings |
   | JS | a HOOT run (`/web/tests?headless` or the module's `test_js` tour) |
   | A subagent did X | `git diff` or a rerun shows X; its report alone is not proof |
   | Task complete | each requested behaviour ticked against a test or a replay; gaps listed |

3. Scope of the run: the affected tests only. Find the Python tests, tours and HOOT suites reached
   through the diff, its dependents, overrides, inherited views and JS imports.
   Show the tag list, then run it. Widen to the whole touched module
   (`/<module>`) only when the change is in a shared helper or framework code
   (`web`, `base`, `mail`, a mixin) or that search finds nothing for a logic
   change. Name every red test in the report and triage it: mine (fails only with my
   change), pre-existing (fails on the base branch too) or flaky (passes on rerun).
4. No new WARNING or ERROR in the log. Expected ones go in `mute_logger`.

## 2. Test first, and prove the test bites

This section owns the order of test and fix, and the proof that the test
is worth something.

1. Bug: write the failing test before the fix. It must fail **on the bug**
   (wrong amount, missing `AccessError`), not on setup, an import or a typo.
   A test that is green before the fix proves nothing.
2. Feature: before each test, name the production change that would make it
   fail. One test, its code, then the next.
3. Revert check, without any git write:
   `git diff -- <fix paths> > /tmp/fix.patch`,
   `patch -R -p1 < /tmp/fix.patch`, run (must fail), `patch -p1 < /tmp/fix.patch`, run
   (must pass). Or run the test in a worktree of the base branch.
   Report both runs.
4. Whether to test and at which level: `odoo-test-guideline` (skip, extend or add;
   Python, HOOT or tour); check changed test files with `odoo-test-check` before
   committing. Whatever the level, go through
   the public flow (`action_confirm`, `button_validate`, a `Form`), not private
   helpers. **(≤19.0)** `SingleTransactionCase` only for read-only tests sharing
   an expensive setup: one test's writes leak into the next.
   Reuse the test class and setup the module already has. Access behaviour
   runs as the persona, never as superuser. One test per behaviour, with
   only the setup that behaviour needs; repeated steps go in a named helper.
   The test lives at the lowest layer that owns the code: an option added in
   `web` is tested in `web`, not in the module that first used it.
5. Expected values are literals from the ticket (`120.0`), never the code's
   own formula (`qty * price_unit`): a tautological assert passes with the bug.
   Test data comes from the business case (`references/business-examples.md`)
   after reusing the module's existing setup: `"Paracetamol 500 mg"`, not
   `"Product A"`.
6. Tag syntax `[-][tag][/module][:class][.method]`.

## 3. Think in invariants where the code has one

Odoo has no property-testing library: use `subTest` over a table of edge
values.

1. Invariants: `sum(move.line_ids.mapped('balance')) == 0`,
   `amount_total == amount_untaxed + amount_tax`, quantities conserved
   through a picking, residual never negative.
2. Idempotence: run the action, cron or compute twice: same result, no
   duplicate records.
3. Round trip: UoM or currency there and back within rounding
   (`currency.compare_amounts`, `float_compare`); `copy()` keeps and resets
   the right fields.
4. Oracle for `[REF]`/`[PERF]`: old code and new code on the same records
   give the same result.
5. Edge rows: 0, negative, half-way rounding, another currency, DST and
   month end, another company, an empty recordset and a multi-record one.
   Also records shaped unlike the simple fixture: a contact or delivery
   address under a company (not only the company itself), a child and a
   parent in any hierarchy, several links where the fixture has one. When
   one rule lives in two places (a field domain and a compute, Python and
   JS), check both on the same data in one test so they cannot drift apart.
6. Every way the value changes: for each compute, onchange, constraint or
   domain you change, list what can change it: each `depends` path, each
   field a user can still edit in that state (read the view; do not assume
   a done record is locked), a related record changing underneath, and
   create, write, copy and import. Pair them with the states that matter
   (draft, done, closed). For a guard that freezes a value ("skip completed",
   "keep a hand-picked subset"), check both directions: the change it must
   block and the change it must still let through. Decide the expected
   result per pair, then act on each case by this table, so the fix stays
   the size of the bug:

   | Case | Action |
   | --- | --- |
   | Breaks in the reported flow | fix + test |
   | Worked before, broken by the fix | fix + test (Tier A: never ship it) |
   | Same mechanism, still broken elsewhere | one line in the PR, or a follow-up task |
   | Rare or pre-existing, other mechanism | note only |
   | Unreachable from any entry point | drop |
   | Already works, framework covers it (a record rule, `active_test`) | at most one assertion, no code |

   Before adding a filter, a domain or a second query, check that the
   framework does not already do it: an o2m/m2m read applies the comodel's
   record rules, so `user.resource_ids` already lists only the allowed
   companies' records.

## 4. False-positive check before reporting a finding

Applies to every finding from `odoo-review`, `odoo-review-plus`,
`odoo-security` and `odoo-code-cleanup`. A pattern hit is not a finding.

1. Restate the claim in one line: what, which trigger, which impact.
2. Who can reach it: public route, portal user, internal user, RPC on a
   public method, cron. If that caller can already do it another way, it is
   not an escalation.
3. Trace from the input to the effect and look for the guard on the way:
   `check_access`, record rules, field `groups=`, `_check_company`,
   `@api.private`, route `auth=` and `csrf`, a `sudo()` applied only to
   records the caller's own search already filtered.
4. Prove it as the persona (`env(user=persona, su=False)` in `odoo-bin shell`; the shell is superuser by default) or with a failing
   test. Code reading only: say so and mark it "needs verification".
5. Argue the false-positive case once, honestly. Severity follows
   reachability and volume, not the scariness of the construct.
6. Several findings: restate all, verify all, then look for combinations.
   Report "N confirmed, M dropped". Zero findings is a valid result.
7. Still disputed after that: ask a second reviewer (human or another model) with the evidence.

## 5. Performance: measure, fix, prove

1. No number, no `[PERF]`. Measure first: a warm `assertQueryCount`
   (deterministic, preferred), `--log-sql`, or the Odoo profiler.
   Recipes in `references/profiling.md`.
2. Where to look first:
   - slow list or form: SQL count, and the computes of the displayed fields;
   - slow button: profile that one call;
   - slow cron: batching and `search([])` without a limit;
   - stuck worker: a stack dump (`references/profiling.md`).
3. Usual causes (rules in `guidelines/performance.md`): an ORM call inside a
   loop over records; `browse(id)` one at a time; a non-stored compute or
   `display_name` that searches per list row; a stored compute with
   far-reaching `depends`; `filtered()` where a domain would do;
   `search([])` with no limit on a growing model in a request path.
   To list the loop candidates in a module, run the ast-grep rule
   `odoo-orm-call-in-loop` (`odoo-review-plus/ast-grep/README.md`); each hit is a lead
   for item 4, not a finding.
4. Not a finding: plain stored-field assignment in a loop (writes are
   flushed in batches through `_write_multi`); one extra query on a single
   record; tests, upgrade scripts, wizards that touch a few records. Still a
   finding: per-call work in an overridden `write` or `create`, tracking or
   constraints run per record, `create` in a loop.
5. `_read_group` returns tuples. **master (20):** the public `read_group` has the
   same signature and also returns tuples (**17.0-19.0:** it returns dicts;
   **19.0+:** `formatted_read_group` for dicts). Check the branch.
6. `@ormcache`: the key holds every input that changes the result (company,
   lang, groups), and the cache is cleared when the source changes.
7. A new index only with `EXPLAIN ANALYZE` before and after.
8. Re-measure the same way, one change at a time. A change that does not
   move the number beyond noise is reverted.
9. Guard the gain with an exact-budget perf test (`@warmup`, `@users`,
   `assertQueryCount(user_x=N)`; for a model, open an existing
   `test_performances.py` in the addons:
   `git grep -l assertQueryCount -- '*/tests/test_performances.py'`).
   Numbers go in the commit's Benchmark section (`odoo-git`); ideas tried and
   dropped go in the PR description or the task lognote.

## 6. Record decisions where Odoo developers look

Odoo repos have no ADR folder. The decision goes where the next reader
will look for it:

1. Commit body: the why, plus one short paragraph on the alternative you
   rejected and why (`odoo-git` body rules).
2. PR description: the longer reasoning, benchmarks, open questions.
3. Task lognote: the functional decision and who took it.
4. Code comment only for a gotcha the code cannot show (`odoo-review-plus` #8).
5. In the same commit as a behaviour change: update `help=`, docstrings and
   test names that describe the old behaviour.
