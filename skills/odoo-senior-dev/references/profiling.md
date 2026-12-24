# Profiling Odoo

Verified on master, 2026-12. Confirm on older
branches with `git grep` before relying on a signature.

## In a test

```python
with self.profile(description="<method> on 100 records"):
    records.<method>()
```

`self.profile(**kwargs)` wraps `odoo.tools.profiler.Profiler`
(`odoo/tests/common.py`). Results land in the test DB's `ir.profile`.

## Query budget test (the regression guard)

```python
@tagged('post_install', '-at_install', '<module>_performance')
class TestPerf(TransactionCase):
    @users('admin', 'demo')
    @warmup
    def test_<method>_queries(self):
        with self.assertQueryCount(admin=12, demo=14):
            self.records.with_env(self.env).<method>()
```

- `assertQueryCount` is only checked on the warm run (`@warmup`). More
  queries than the budget fails; fewer only logs at INFO, so lower the
  budget when you improve it.
- `assertQueries([...])` matches the exact SQL, `...` as wildcard, when the
  shape of the query matters.
- Real example: an existing `test_performances.py` in the addons
  (`git grep -l assertQueryCount -- '*/tests/test_performances.py'`).

## In odoo-bin shell

```python
from odoo.tools.profiler import Profiler
with Profiler(db=env.cr.dbname, description="x", collectors=['sql', 'traces_async']):
    env['<model>'].browse(ids).<method>()
env.cr.commit()   # the shell rolls back on exit: commit only on a throwaway DB
```

Collectors: `sql`, `traces_async` (default pair), `qweb`, and
`PeriodicCollector(interval=0.01)` for sampling. `disable_gc=True` gives
steadier timings. Shell traps: `odoo-bin shell` runs as superuser, and rolls back on exit unless you `env.cr.commit()`.

## In the UI

Debug mode, then "Enable profiling" in the debug menu (an admin sets the
expiry, `base.profiling_enabled_until`). Reproduce the action, open
Settings > Technical > Profiling (`base.action_menu_ir_profile`) and the
flame graph at `/web/speedscope/<id>`.

## SQL only

- `--log-sql` (same as `--log-handler=odoo.sql_db:DEBUG`) or
  `--log-level=debug_sql` on a throwaway server.
- Delta of `env.cr.sql_log_count` around a call in the shell.

## Stack dump of a stuck worker

`py-spy dump --pid <pid>` or `py-spy record -o
/tmp/flame.svg --pid <pid>`. py-spy may not be
installed here and may need ptrace rights; installing it is the user's call.

`--dev` (`access, qweb, reload, xml`) holds debug aids only; none of them
profiles.

## Reading a profile

- The same query repeated N times: an ORM call in a loop. To find the
  loop in the code, run the ast-grep rule `odoo-orm-call-in-loop` on the
  module (`odoo-review-plus/ast-grep/README.md`) and match its hits
  to the repeated query.
- Computes under `web_search_read`: a non-stored field in the view.
- Time in `_flush` or recompute right after a `write`: far-reaching
  `depends` or per-record work in an override.

## Raw SQL, locking and crons

Injection rules (`SQL()`, never string formatting) are `odoo-security`'s; the
no-commit rule is `odoo-guidelines` (`guidelines/orm.md`). What is left:

- Cache coherence around `cr.execute` on ORM tables: `env.flush_model([...])`
  (or `records.flush_recordset()`) before reading or writing with SQL, and
  `env.invalidate_model([...])` after an SQL write, or the ORM serves stale
  values and later overwrites yours.
- Row locks in a request: keep them short. **19.0+:** prefer the ORM helpers
  (`records.lock_for_update()`, `records.try_lock_for_update(limit=)`,
  which use `SKIP LOCKED`); **17.0-18.0:** write `SELECT ... FOR NO KEY UPDATE
  SKIP LOCKED` with `SQL()`. `NOWAIT` aborts the transaction on contention:
  core uses it where failing at once is the point (the next number in
  `ir_sequence.py`, the order being paid in `website_sale`), not to skip a row.
- Crons over a growing table: bounded batches plus the progress API
  (`references/version-deltas.md`, "Cron progress"). **18.0:**
  `_notify_progress(done=, remaining=)` only records progress: process one
  batch per run and let the cron re-run while `remaining > 0`. **19.0+:**
  `_commit_progress(processed, remaining=)` commits each batch: call
  it inside the loop and stop when it returns no time left. No other
  `cr.commit()` in a cron.
- Concurrency errors (serialization failure, lock not available) are
  retried by core for requests and handled by the cron runner
  (`ir_cron.py`, `PG_CONCURRENCY_EXCEPTIONS_TO_RETRY`); do not catch them to
  hide them.
