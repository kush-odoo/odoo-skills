---
name: odoo-review-plus
description: >-
  Senior-developer review on top of odoo-review, and handling of PR review
  comments. Senior mode: is the change hacky or overkill, can it be shorter or
  DRYer, does it reuse existing fields and helpers, keep behaviour, belong in
  this task or a new one, need separate commits, forward-port cleanly, and
  are the tests and docstrings lean. PR-feedback mode: fetch the comments of
  an Odoo pull request, decide per comment to fix, counter with evidence or
  answer, draft the replies and apply agreed fixes. Use when the user asks for
  a senior or techno-functional review, whether something is hacky, overkill,
  DRY or a good approach, or shares PR review comments to check, answer or
  counter.
---

# Odoo review plus

`odoo-review` checks the house rules file by file. This skill asks the
questions a senior reviewer asks about the *design*. Run `odoo-review`
first when the change is not yet reviewed, then this, except for a small diff:

## Quick pass (small diff)

For about 30 changed lines or fewer outside tests, one concern, and nothing
touching access rules, `sudo()`, controllers, raw SQL, money or quantities,
shared framework code or stored fields. It replaces `odoo-review` and senior
mode; any doubt about the limits means the full review.

1. Read the diff with the whole functions around it.
2. Does it do what the ticket asks, and only that? Is there a smaller way
   (one path, an existing helper or option)?
3. Which input or state breaks it: empty or multi-record, `0`, another company?
4. Who else uses what changed: overrides, callers, views (`git grep` the name)?
5. Is there a test that fails without it, or a stated reason for none?

Open a guideline section only for a rule you are unsure about. Report the
findings in the senior-mode format, or "quick pass: nothing found".

## Senior mode

Review the diff (`git diff origin/<target>...HEAD`, both repos when the
task spans community and enterprise) as the senior who must approve it.
An earlier "LGTM" from someone else does not lower the bar.
For work in progress, also read uncommitted and untracked files
(`git status --short`): a new test or model file is invisible to the
branch diff.
For shapes grep cannot see (an ORM call in a loop, an override without
`super()`, sudo into write, SQL built with `%`), run the ast-grep rules on
the changed files (`ast-grep/README.md` in this skill) and read
each hit; a hit is a lead, not a finding.

A diff outside an addon has its own questions:
- `upgrade/migrations`: does it run on a database without the module or the
  record, twice, and on millions of rows (SQL in batches, no ORM loop)? Is it
  in the folder of the version that makes the change, and are xml ids, stored
  filters, server actions and studio views that name the old field handled
  (`util.rename_field`, `util.remove_field`)?
- `odoo/orm`, `odoo/fields`, `odoo/tools`: every addon is a caller. Look for
  overrides of the changed method in both repos, a changed query count, cache or
  flush order, and a test next to the ORM's own (`test_base` on 20.0 and master, `test_orm` or `test_new_api` before).

Ask of each change:

1. **Simplest correct version?** Fewer lines, one code path, no
   speculative generality. A one-off helper, a flag nobody sets or a loop
   that the ORM does in one call is a finding. Shorter is not the goal on
   its own: keep a well-named helper used in several places, and do not
   merge unrelated methods to save lines. Helpers, fields or `patch()`
   members the change leaves unused: list them with `odoo-code-cleanup` and
   ask before removing. Also a finding: a fix that quietly changes a second
   behaviour the ticket never asked about (it shows as an existing test
   edited to match), and a new test that repeats what another test in the
   diff or the module already checks.
2. **Hacky or overkill?** Hidden assumptions (`records[:1]`,
   `ids[0]` when several can exist: show a case where they do), filtering
   that a domain or `filtered_domain` already does, recomputing a value a
   stored field already holds (a stored `<field>` read back through a
   compute), extra
   `depends` paths that trigger needless recomputes, `sudo()` to dodge a
   rule instead of fixing access. Odoo sharp edges too: a domain built
   conditionally that can end up `[]` (matches every record); `0`/`0.0`
   read as `False` (`if record.<numeric_field>:`); **(≤19.0)** `get_param()`
   returns strings, so `'False'` is truthy (**saas-19.1+:** `get_bool()`, `get_int()`, `get_str()`); `except Exception: pass` or a bare `return False`
   that hides a failed check. The same in JS: `x || def`, `x ? a : b` or
   `if (x)` where `0` or `""` is a valid value (use `??` or `!= null`); `?.`
   on something that can never be missing; using the return value of a
   `super` method that returns nothing.
3. **Reuse and placement.** An existing field, compute, helper, mixin or
   override point in the same or a parent module that does this already
   (`git grep`; on a wide search, ask a fast read-only subagent for
   file:line candidates, and judge them here).
   Before accepting a new `search`/`searchRead`/RPC, check whether the value
   is already loaded: a field of the record or its relations
   (`user.resource_ids` instead of searching `resource.resource` by user),
   the record specification of the JS model. Before a workaround in an
   action context or a component, look for an existing widget or option
   (`rg -F 'registry.category("fields").add'`) and for the view as the place to
   set it. When the same check is needed by several callers, put it inside
   the function they all call, not at one call site.
   Logic belongs in the module that owns the concept: a
   `<module_a>` branch inside a `<module_b>` method (`if record.<module_a_field>:`),
   a `self._name == '...'` test in a generic method, or a context flag bolted
   onto an unrelated flow belongs in an override in the bridge module
   (`<module_a>_<module_b>`).
4. **Behaviour.** What changes for existing records, other entry points
   (create, write, import, copy, onchange, RPC) and other companies. A
   refactor must not change behaviour: say how that was checked. In its
   tests, changed calls, imports or locations are fine; a changed expected
   value or a dropped assertion is a behaviour change.
   When standard or shared code replaces custom code, list what the old code
   selected (domain, `filtered`, states, types) and where the new path keeps
   each; a dropped case is the PO's call.
   Before proposing to remove or rewrite an existing line, read its history
   (`git log -L <a>,<b>:<file>`, `git blame`): a guard like
   `if not self: return` or `with_context(active_test=False)` is often a
   past fix, and undoing it reintroduces that bug: name the commit.
   For each guard or domain the diff adds, write the case it must still let
   through and the case it must block. Walk the timeline: a record that
   enters the guarded state *before* the data it waits for arrives (an
   order confirmed, then given its pricelist; a line added to the source
   document later), a contact under the company rather than the company, a
   done record reopened. For a value the diff changes (a `stop`, a date range, a
   context key), list every reader and what each uses it for: a reader that
   uses it for another purpose (overlap, masking, filtering) than the one
   being fixed is a behaviour change; prefer a new key for the new purpose.
5. **Spec and scope.** Read the task (odoo.com task, PR description, the
   spec brief) and list what it asks that the diff misses or only half
   does; report these apart from the code findings. Then: does everything
   in the diff belong in this task? A real but separate problem is
   a new task; a refactor or improvement next to a fix is a separate
   commit ([REF]/[IMP]), so it can be reviewed and reverted alone.
6. **Forward-port.** **(stable):** no stored field or signature
   change, and the touched code exists on the next branches. **master (20):** a
   renamed or removed field, model, xmlid or selection value, a field whose
   type changes, a module merged, renamed or moved, a setting moved to
   another module, or a stored compute whose result changes, needs a script
   in the `upgrade` repo
   (`migrations/<module>/<version>/pre-*.py` or `post-*.py`): flag it when
   it is missing.
7. **Tests.** One regression test that fails without the fix; merge tests
   that check the same thing; drop tests that only re-test the framework
   (markup rendering, ORM basics). Level and need: judge them
   with `odoo-test-guideline`, removals with `odoo-test-check`. Prove the regression test bites with the
   revert check of `odoo-senior-dev` §2.3 rather than by reading it, unless
   its red run before the fix is already on record; a test
   that stays green is a finding (name the missing assertion). Check the
   Runbot builds of both repos.
8. **Comments and docstrings.** Short and human; say why, not what.

Output: numbered findings, most important first. Each one: the
`file:line`, the problem in one or two lines, the proposed change as a
small before/after, and the concrete case it protects against. Mark each
**blocking** (wrong behaviour, data loss, access, stable-policy break),
**should** (design, reuse, tests) or **nit** (optional; never block on
taste). Only Tier A can be blocking: the diff breaks something that
worked, crashes, loses data, opens access or breaks stable policy. Design,
reuse, overkill and test shape are Tier B: should or nit, however sure you
are. Mark each **confirmed** or **needs verification** after the
false-positive check of `odoo-senior-dev` §4. Defects `origin/<target>`
already has go in a separate **pre-existing** list. Close with what you
could not review (enterprise half missing, JS not run). End with a
verdict (good to go / needs the listed changes) and let the user pick
which numbers to apply ("apply 1, 3"). Apply only the picked ones, and
do not commit unless asked.

## PR-feedback mode

1. **Fetch.** From a PR or review link:
   - inline comments: `gh api repos/<owner>/<repo>/pulls/<n>/comments`
   - one review: `gh api repos/<owner>/<repo>/pulls/<n>/reviews/<review_id>/comments`
   - conversation: `gh pr view <n> -R <owner>/<repo> --comments`
   Pasted comments work the same way.
2. **Judge each comment** against the code at the PR head, not from
   memory: read the lines it points at and test the claim (run the case,
   grep the callers). Classify:
   - **Fix**: the reviewer is right. Propose the change, and run it
     (the case from the comment, the module's tests) before drafting the
     reply, above all a clever domain or expression: a fix the reviewer
     finds wrong costs another round.
   - **Counter**: the current code is right. Give the evidence: the case
     that breaks with the suggestion, the commit or rule behind the code,
     where standard already does it (`git grep`). For the user, not in the
     reply: the reviewer's strongest comeback and its answer, one line each.
   - **Answer**: a question. Answer it, and add a code comment if the
     next reader would ask the same.
   - **Out of scope**: valid but separate; propose a follow-up task.
   - **Unclear**: draft a question for the reviewer and hold every fix that
     may depend on the answer; do not apply the clear half first.
   Before agreeing, check the suggestion on the PR's target branch: an API
   that exists only in master is wrong on a stable-branch PR (`odoo-review` Version
   traps). If it contradicts a decision the user already made, ask the user first.
3. **Show** a table: comment, verdict, one-line reason (for a real bug, also
   the check above that should have caught it, or "none"); then the drafted
   replies: short, plain, factual.
4. **Apply** the agreed fixes, then grep each fixed pattern in the whole PR
   diff (every commit, the mirrored path, the tests) and fix those hits too;
   outside the diff, follow the table of `odoo-senior-dev` §3. Run the
   module's tests, and propose amend
   vs fixup commit (`odoo-git`). Never post a reply or push without
   the user's go: both are visible to the reviewer at once. Once the user says go,
   post each reply in its own thread
   (`gh api repos/<owner>/<repo>/pulls/<n>/comments/<id>/replies -f body=...`),
   not as a top-level PR comment.
