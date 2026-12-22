# Relearn a scope

Use this when `drift_check.py` reports missing names, when a commit since the guide's "Verified on" date
contradicts it, when a new module joins the scope, or to write a guide that does not exist yet.
Everything runs read-only on the current checkout.

## 1. See what moved

```sh
S=<skill dir>/scripts
python3 -I -B $S/drift_check.py scopes/<scope>.md      # names the guide uses that are gone
python3 -I -B $S/scope_map.py <scope>                  # modules present, depends, models
python3 -I -B $S/scope_map.py <scope> --overrides      # who overrides what now
```

For each missing name: `git log -S'<name>' --oneline -- <module>` in the right repo finds the commit that
renamed or removed it. Its message says what replaced it, and why.

## 2. Learn the flows from the tests

```sh
python3 -I -B $S/test_flows.py <scope or module>                 # every test: what it drives, what it asserts
python3 -I -B $S/test_flows.py <module> --grep <word> --full     # one flow, with the comments of each test
```

- Test names and docstrings are the most reliable description of a behaviour: someone wrote them to pin it.
- Read the tour steps for the user-level flow (menus, buttons, what the user sees).
- A behaviour with no test is a risk to note in the guide, not a fact to rely on.
- For one important test, read its body: the setup shows the data a flow needs (persona, company,
  calendar), and the asserts show what must stay true.

## 3. Learn the traps from the fixes

```sh
python3 -I -B $S/fix_patterns.py <scope> [--since "1 year ago"] [--grep <word>]
git -C <enterprise> show <hash>                                   # the diff and the why of one fix
```

- A theme that keeps coming back is a trap: write it with the rule that avoids it and the test that
  catches it.
- Read the diff of two or three fixes per theme: the fix shows the right pattern, the test shows how to
  reproduce.

## 4. Write or update the guide

Keep the same sections: Mental model, (Working time or the scope's core mechanism), Flows, Invariants,
Traps, If you touch ... also check, Tests, Versions. Rules:
- Behaviour and rules first; method names only as pointers in backticks, so drift_check can verify them.
- Put `**20.2+:**` before the names only newer branches have: `drift_check.py` skips them on older ones.
- Every trap says how to avoid it and which test proves it.
- Do not copy line numbers into a guide: they go stale first.
- Update the "Verified on" line with the branch and date.

## 5. Check before you commit

- `drift_check.py scopes/<scope>.md` prints OK.
- Two claims of the new text checked by hand against the code (one flow, one trap).
- The commit message says which branch the guide was verified on.
