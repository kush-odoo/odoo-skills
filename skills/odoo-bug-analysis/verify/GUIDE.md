# Odoo Bug Verifier

Turn a bug report into a verified verdict: **exists? root cause? root version? fixed? where?**
Work from the git history of the local `odoo/` and `enterprise/` checkouts
(these are read-only investigations: do not modify code or commit unless asked).
This is a pure technical investigation, so skip business-case questions and just investigate.

## Why history, not memory
Odoo keeps many stable and `saas-*` branches. The same fix has a different hash on each
(forward-ports are cherry-picks), and files get renamed or moved between versions
(e.g. `<model>.py` -> `<model>_<part>.py`, `.scss` -> `.css`). Answering from memory or
from `master` alone gives wrong "fixed in" claims, so verify per branch.

## Workflow

1. **Understand the report.** Extract: module, model/view/component, user steps, error text
   or visual symptom, and any traceback. Read the traceback bottom-up: the last frame
   in the app code (not the ORM) is usually where to start; the first frame in an
   addon shows who triggered it. For screenshots, identify module + view + CSS/JS
   area from visible UI (e.g. mobile + folded section -> form CSS).
2. **Locate code.** Find the repo (`odoo` community vs `enterprise`), module, and
   current branch (`git branch --show-current`; version in `odoo/release.py`).
   Grep the symbols from the traceback or symptom. For access errors read the
   `ir.access.csv` / record rules; for multi-company issues check `company_id`
   defaults, `with_company`, and `env.company` vs `self.env`.
3. **Find the root cause** by reading the real code path, not guessing. State it as a
   chain: trigger -> faulty line (`file:line`) -> why it fails -> why other users
   (e.g. admin) don't see it. If you only read code and did not execute the repro,
   say so explicitly; do not claim "reproduced".
   If the cause is not obvious, find the working twin: the same flow in a
   sibling model or module (the flow works on `<model_a>`, not on
   `<model_b>`), or the same file on a branch where the bug is absent
   (`git diff origin/<good_version> origin/<bad_version> -- <path>`), and list every
   difference before picking one.
   Before proposing a fix, narrow where the bug happens and where it does
   not (one screen only, one entry point, one record shape): the smallest
   such set usually names the real cause. Look for an existing option,
   widget or hook in the framework or owning module before writing a
   workaround, and list the other code that reads any value the fix
   changes (a `stop` date, a context key).
4. **Check the fix on the history.** Search commits touching the area:
   - `git log -i --grep='<keywords>' -- <paths>` (subject/body)
   - `git log -S'<exact code string>' -- <path>` (pickaxe: when a line was added/removed)
   - `git log --follow` for renamed files; `git blame -L a,b` for the culprit line.
   A candidate is a fix only if its diff actually addresses the reported mechanism; read
   the diff. Note `closes odoo/odoo#NNN` and `X-original-commit:` trailers: they give
   the PR and link forward-ports to the original commit.
5. **Find the root version (when introduced).** Find the commit that introduced the
   faulty code (`git log -S`, `git log --diff-filter=A`, blame), then list
   which branches contain it: `git branch -r --contains <hash>`. Also check older
   branches by inspecting the file directly, because history may differ after
   renames/moves. The root version is the oldest stable/saas branch that has the
   faulty code.
   When the history search finds nothing but you know a good and a bad
   commit and have a test or shell script that shows the bug, bisect in a
   worktree, never in the user's checkout:
   `git -C <repo> worktree add --detach ../<repo>-bisect-<topic> <bad>`,
   then `git bisect start <bad> <good>` and `git bisect run` a script that
   runs the test (`--test-tags /<module>:<Class>.<test>`) on a throwaway DB
   and exits 125 when the module does not install at that commit. For a
   community/enterprise pair, bisect one repo and keep the other pinned.
   End with `git bisect reset`, then remove the worktree.
6. **Per-branch matrix.** For each relevant branch (stable `N.0`, `saas-N.M`, `20.0`,
   `master`), check whether (a) faulty code present, (b) fix present. Use
   `git show "origin/${b}:<path>"` and `grep -F` on exact strings, or `git log
   origin/${b} --grep`. Fix hashes differ per branch, so match by subject or
   `X-original-commit`, and give the hash for each branch.
7. **Verdict** in the format below.

## Shell pitfalls (learned the hard way)
- zsh treats `$b:h` / `$b:t` as modifiers: always write `"origin/${b}:path"`.
- Use `grep -F` for code strings containing parentheses/dots.
- `git branch -r --contains` can list hundreds of dev branches: filter with
  `grep -E '^  origin/(master|[0-9]+\.0|saas-[0-9]+\.[0-9]+)$'`.
- Refs may be stale: run `git fetch -q origin` (or `./tools/git-helper.sh fetch`) when the
  answer hinges on a recent fix, and mention if you could not fetch.
- A file missing on an old branch usually means it was moved, not that the bug is absent:
  `git grep -n '<symbol>' origin/${b} -- <module>`.
- Several bugs in one message: handle each separately, and run independent
  searches in parallel.

## Output format
Start with the one-line verdict, then the sections:

**Verdict:** Exists / Not reproducible in code / Already fixed in <branches>

**Root cause** - the chain, with `file:line` references.

**Root version** - oldest branch with the faulty code + introducing commit (hash, date, subject).

**Fix status** - table: Branch | Faulty code? | Fix commit (hash) | PR. Say
"not fixed" plainly if no commit addresses it, and list the branches checked.

**Caveats** - what was only code-read (not run), stale refs, anything unverified.

Offer (do not apply unprompted) a suggested fix, which should be the smallest change
at the root cause, plus any data fix needed for existing databases and a regression
test idea. If the user then wants other bugs from the same root cause or what the
fix could break, continue with the related mode (`related/GUIDE.md`).

## Example (template, not a real bug)
Report: "<persona> gets <error> on `<model>` when <action>." -> Root cause:
`<method>` (`<file>:<line>`) does <faulty step>, so <wrong value> is used,
which <persona> cannot <read/write> (<rule or constraint>).
Root version <version> (introduced by `<hash>`), present unchanged in
<version>...master, fixed by `<hash>` on <branch> / no fix found.
