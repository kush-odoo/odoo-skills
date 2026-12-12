# Confidence and Report Format

Each verified candidate becomes one finding with a confidence, a proposed
change and its companions. Candidates that fail verification are dropped, not
reported.

## Confidence

| Level | Meaning | Typical evidence |
| --- | --- | --- |
| **High** | Removing or simplifying it cannot change behaviour on the stated branch. | Provable from the file or manifest alone (constant condition, write-only local with no side-effect RHS, `super` method absent from the whole parent chain, selector with no emitter after dynamic-name triage, guard on a module in the hard dependency closure). |
| **Medium** | Very likely obsolete, one reasonable doubt remains. | Repo-wide search found no reader, but the name could be read by a downstream module (context key, `!default` variable, public kwarg), or a policy input was assumed. |
| **Low** | A signal worth a human look. | Version gate without the minimum supported version, public method parameter, dynamic-name suspect, `!important`, "remove in master" marker on a stable branch. |

Each category has a **default confidence** in `categories_*.md`. Verification
can raise it (provable) or lower it (a false-positive hazard applies). Never
raise it because a scanner reported the hit.

## Proposed change

Pick one per finding:

- **Remove** the line, statement or attribute.
- **Simplify** to the fixed outcome (replace `if cond: A else: B` by the live
  branch; drop an always-true guard but keep its body).
- **Replace** with the supported API (deprecated call, legacy syntax).
- **Ask**: the intent is unclear (removal marker without owner, last reader
  removed in a commit that does not mention it).

## Companions

List everything that must change together, or the removal breaks or leaves
new dead code behind:

- a removed field: its view nodes, `@api.depends`, `_compute`/`_inverse`,
  security, tests, translations;
- a removed prop or state key: the parent that passes it, the template that
  reads it, the tests;
- a removed template or record: the xmlids that reference it, manifest
  entries, upgrade script for stored data;
- a removed SCSS variable or mixin: its `!default` overrides and users in
  other bundles;
- tests that exercise the removed line.

When a removal changes stored data or an xmlid, say that an upgrade script
(`upgrade-util`: `remove_field`, `remove_view`, `remove_record`) may be
needed on stable branches.

## Report format

Group by module, then by file. One finding per entry; same-category findings
in one function may share an entry.

```markdown
<module_name>
- <path/relative/to/module>#L<start>[-L<end>] (<Class.method | template | selector | rule>)
  - [<ID>] <category name> | <High|Medium|Low> | <Remove|Simplify|Replace|Ask>
  - Evidence: <what was checked and found; for T2, the search and its result
    including tests; for T3, the version assumption>
  - Change: <the concrete edit, or the live branch to keep>
  - Together with: <companions, or "nothing">
  - Caveat: <only if a doubt remains: public/RPC, downstream module,
    other branch, soft dependency>
```

Then a closing summary:

- counts per family and per confidence;
- the assumptions used (branch, current and minimum supported version,
  dependency set searched);
- categories scanned and categories **not** scanned, so the user knows what
  silence means.

Do not report a category as clean unless it was scanned. "No findings" means
"scanned, no verified findings", and the summary says which scanners ran.

## Group order

Report High first, then Medium, then Low. Put findings that share a root
cause (one removed field leaving a depends entry, a compute, a view node and
a test) in one entry with the root cause named once.
