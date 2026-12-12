# Odoo Related Bugs Finder

Take one Odoo bug (and ideally its proposed fix) and discover *other* genuine
defects that come from the same root cause, the same implementation pattern, or
the fix itself. The reported bug is the starting point, not the boundary: a
defect in one workflow often means the same wrong assumption lives in sibling
fields, models, roles, companies or flows.

## Inputs

The user may fill any of: Module, Steps to Reproduce, Original Issue
(traceback/screenshot), Root Cause, Technical Details (models, fields, methods,
commits), Proposed Fix. Template placeholders like `[Module Name]` mean the
section is empty. Work with what exists; do not stall asking for the rest.
If the root cause or fix is missing and the code is available (odoo repos,
a commit/PR), read it, since grounded findings beat speculation. If neither is
available, state the assumed root cause explicitly and lower confidence.

## Method

1. **Pin the root cause.** Write one sentence: which wrong assumption does the
   code make (e.g. "uses `env.company` instead of the record's company",
   "default computed once at install", "record rule ignores `company_ids`")?
   Everything that follows must trace back to it.
2. **Locate the blast radius in the code.** When source is available, grep for
   the same pattern: sibling fields/models, other callers of the changed method,
   overrides in other modules (`super()` chains), `sudo()` paths, XML views and
   data files, onchange/compute/inverse counterparts, reports, portal/website
   controllers, cron jobs, import/export. Each hit is a candidate. Hand the
   cross-repo listing (callers and overrides in odoo and enterprise) to a
   fast read-only background subagent with a narrow question, and keep judging the root cause meanwhile.
3. **Probe the dimensions** in `related/references/probe-checklist.md` (roles, companies,
   create vs write, existing vs new data, config order, upgrade, fix side
   effects). Read it, but only keep a probe if it plausibly yields a *visible*
   defect for this bug.
4. **Check the proposed fix** separately: does it correct existing records,
   other companies, other entry points (create, write, import, copy, API,
   onchange)? What does it change for users who relied on old behavior?
5. **Verify when you can.** If a source tree is at hand, confirm or refute each
   candidate by reading the code, and mark it Confirmed vs Needs validation.
   If you can run a DB/UI, prefer confirming through the UI path.
6. **Filter hard.** Drop anything with no observable symptom, anything generic
   ("test with different users") without a concrete defect mechanism, and
   duplicates that are the same underlying problem reworded. Fewer, real
   findings are worth more than a long list; there is no minimum count. A
   valid outcome is "no further related issues found" plus the fix-coverage gaps.

Prefer scenarios a tester can reproduce through normal UI configuration and
operations. Technical-only findings are fine when they are a genuine coding
drawback (missing `company_dependent`, no migration script, unguarded
cross-company link), and should say so.

## Output format

Use exactly this structure, so findings can be pasted into separate tickets.

Start with a 2–4 line **Root cause understanding** (and the assumed/confirmed
status of it), then for each finding:

```
### Issue [N]: [Specific bug title]
**Description:** what is wrong and why the original root cause implies it.
**Business Impact:** who is affected and how.
**Preconditions:** config, users/groups, companies, records, data.
**Steps to Reproduce:** numbered, UI-first, with menu paths and exact values.
**Expected Result:**
**Actual/Potential Result:** observable symptom (error text, wrong value, missing record, leaked data).
**Connection to Original Bug:** root cause / fix link.
**Classification:** UI-Reproducible | Real-World Business Scenario | Technical Implementation Drawback | Regression Risk
**Confidence:** High | Medium | Low  (plus Confirmed in code / Needs validation)
```

Confidence: High = strong technical or logical justification (ideally seen in
code); Medium = plausible, needs validation; Low = edge case with thin evidence.
Pick one classification, the most fitting.

End with:

1. **Summary table:** `# | Related Bug | Classification | Confidence | Priority`
   ranked by business impact, likelihood, ease of reproduction, and scope.
2. **Final Recommendation:**
   - most important issues to test first;
   - extra regression scenarios for the test suite;
   - missing validation or implementation considerations in the proposed fix;
   - a clear verdict: is the fix sufficient for the broader problem, and if not,
     what is missing.

## Tone

Be investigative, not descriptive: say *why* the code would fail, name the
model/field/method, and give concrete test values. Separate what you confirmed
from what you suspect, and never present a guess as a fact.
