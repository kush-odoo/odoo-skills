# Runtime debugging on the checked-out branch

Use this when reading code and history is not enough: the question is
*what actually happens* at runtime (which value, which call, why
`undefined`), usually on the branch the user already has checked out.
Do not switch branches or create worktrees unless asked.

Interactive debuggers (`breakpoint()`, pdb, DevTools pauses) block a
server you cannot type into, so observe instead: run the code path from a
script and print, or add temporary logs and remove them afterwards.

Before each run, write one line: "I think X because Y; if so, the script
prints Z." Change one thing per run. A run that refutes it gets a new
hypothesis, not an extra patch on top.

## Localize the layer first

Find which side is wrong before instrumenting anything: look at the RPC
that loads the value (`/web/dataset/call_kw/<model>/<method>`,
`web_search_read`, `onchange`), in the browser or with
`page.on("response", ...)` in a headless browser (Playwright). Wrong in the
response: follow the Python section. Right in the response but wrong on
screen: follow the JavaScript section (props, field widget, sample data).

## Python

1. **Reproduce from a script**, not the UI: an `odoo-bin shell` script on a
   test DB that calls the method with realistic records and prints the
   values along the way (shell traps: superuser
   by default, rollback on exit).
2. **Trace the call chain**: list every override of the method
   (`git grep -n "def <method>("`) and in which order they run for this
   model (the module dependency order, `type(record).mro()` in the shell).
3. **Temporary instrumentation** when the script cannot reach the point:
   `_logger.warning("DBG %s", value)` in the code, run the flow, read the
   log, then remove every `DBG` line (`git diff` must show none at the end).
4. **SQL and ORM**: `--log-sql` or `--log-handler=odoo.sql_db:DEBUG` on a
   throwaway server for queries; the `env.cr.sql_log_count` delta around a call, or
   `assertQueryCount` in a test (`odoo-senior-dev` §5).

## JavaScript (Owl, views, sample data)

1. **Read the data path first**: which service or model loads the value
   (`orm.call`, `webSearchRead`, `fields_get`, `load`), and with what
   `context`/`props`. Grep where a key is set and where it is read.
2. **Observe in a real page** in a headless browser (Playwright) or the dev tools: capture
   console output and evaluate in the page:
   **16.0+:** `odoo.__WOWL_DEBUG__.root` gives the root component;
   `page.on("console", ...)` collects temporary `console.log` lines you
   added (remove them afterwards).
3. **Reproduce in a HOOT test** when the case is about mock or sample data:
   the test's mock server (`defineModels`, `onRpc`) shows exactly which
   fields and models exist.
4. **Sample data** (`isSample`): when a view has no records, the
   `SampleServer` (`web/static/src/model/sample_server.js`) fakes them from
   the fields the view requests. Fields or related models it does not
   know come back empty or `undefined`, which real data never does. Check
   whether a bug reproduces with real records before fixing anything for
   sample mode.

## When it does not reproduce

Before calling it not reproducible, compare your setup with the reporter's
and say which points you checked:
- the exact version (`<version>` vs `saas-<version>`, the Runbot build's commit);
- installed modules: an extra module may override the method
  (`env['ir.module.module'].search([('state', '=', 'installed')])`);
- the user's groups, allowed companies, lang and tz;
- the data shape: demo vs real, one record vs thousands, archived records.

Intermittent: suspect cache or prefetch (`invalidate_recordset`), a context
key leaking from the caller (`with_context`), crons or concurrent writes
(`SerializationFailure`), and time (`freeze_time`, user tz vs UTC).

## Report (detailed, readable, not TL;DR)

1. **Question**: what we are trying to explain, in one line.
2. **How I checked**: the numbered steps you ran, with the script or
   command and `file:line` of each piece of code involved.
3. **What happens**: the call chain from the user action to the wrong
   value, step by step.
4. **Root cause**: one or two sentences.
5. **Options**: each possible fix with what it changes and its risk
   (behaviour change, forward-port, other callers).
6. **Recommendation** and what to verify after the fix.
