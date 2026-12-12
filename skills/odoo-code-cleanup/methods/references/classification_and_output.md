# Classification Taxonomy & Report Format

Every method the inventory turns up ends in exactly one bucket. Only the last
three are reported.

## The six classifications

| Label | Meaning | Reported |
| --- | --- | --- |
| **Used** | At least one class/model-resolved reference in production code (anything outside `tests/` and `static/tests/`). | No |
| **Framework Invoked** | Tagged with a `framework_hook`, or dispatched by an Odoo convention listed in `framework_hooks.md`. | No |
| **Overridden / Inherited** | Overrides a base-class or patched method that the parent chain still defines and calls. | No |
| **Test-Only** | No production reference, but at least one test references it. | Yes, with a way out |
| **Potentially Unused** | No resolved reference, but something prevents a confident verdict: unresolvable dynamic dispatch, or a base class that could not be inspected. | Yes, uncertainty stated |
| **Unused** | No reference in production or tests, no framework dispatch, no dynamic-dispatch escape. | Yes |

A public Python method (no leading `_`, no `@api.private`) on a model is
reachable over RPC even with no internal caller. Report it in whichever bucket
the evidence gives (Unused or Test-Only) and end the reasoning with: "It's a
public method, so external RPC callers can't be ruled out."

### `patch()` members

- Calls `super.X()` and the target still defines `X` with callers: Overridden.
- Calls `super.X()` and the target no longer defines `X`: Unused (orphaned
  override).
- No `super` call and at least one production caller: Used.
- No `super` call and no caller: Unused (dead patched helper).

## Test-Only methods

A method written for a business flow or for the frontend can lose its last
production caller (a button, an `orm.call`, a controller) while tests keep
calling it. The tests then keep dead code alive and give false confidence:
they pass, but they exercise a path no user can reach. A count of references
that includes `tests/` hides these, so count production and test references
separately for every candidate.

For each Test-Only method, find out why it is test-only and recommend one way
out. The git history of the production caller is the main evidence.

| Situation | Way out |
| --- | --- |
| The tests exist only to test this method. | Remove the method and those tests together. |
| Tests use it as a shortcut to drive a flow, and production now reaches the same behaviour through another method. | Name the live method and say how the tests can call it instead, then remove the dead one. |
| Tests use it as a setup helper and there is no live equivalent. | Move it into the test code (a test helper or common class) and remove it from the model. |
| The production caller was removed in a commit whose message does not mention it (a follow-up, a migration, a view cleanup). | The removal may be accidental. Recommend asking the author whether the caller should be restored; do not recommend deletion. |
| It is a deliberate external entry point (documented API, called by another service). | Keep. Say what evidence shows this. |

State in the reasoning: which tests call it (file and line, or a count per
module when there are many), which commit removed the production caller, and
the recommended way out. Tests in dependent modules count, and must be listed,
because removing the method breaks them too.

## Git archaeology

Run `scripts/git_archaeology.sh` only for methods with no production
reference: the Unused and Test-Only buckets. Methods settled as Used,
Framework Invoked or Overridden never need it. For each hit, read the commit
to learn two things: what introduced the method, and what removed its last
production caller. If the method was never called since it was added, say so
("It has never been used. <sha> added it together with …").

## Output format

Group findings by module. One finding per method:

```markdown
<module_name>
- <module_name> | <relative_file_path>#L<start>-L<end> (<signature>)
  - Reasoning: <what was checked and found> + <commit that added it or removed
    its last caller, with what that commit did> + <way out for Test-Only> +
    <caveat: public RPC, companion code to remove with it, ask the author>.
```

Signatures:

- Python method: `(def <name>)`; a route adds `, route <path>`
- JS method or getter: `(<name>)` or `(get <name>)`
- `patch()` member: `(patch <Target>: <name>)`
- Registry entry: `(registry <category> "<key>" / <ClassName>)`

Write the reasoning as plain sentences a developer can act on. When removing
the method leaves other code without users (a constant, an import, a CSS file,
a patch in a dependent module), name it so it goes in the same change.

End every report with:

```markdown
Note to Dev:
Line references are indicative and may vary depending on the current state of
the codebase or subsequent code changes. The findings are based on the code
and references reviewed at the time of analysis. Before removing any item,
verify that it has no remaining internal or external dependencies,
particularly for public methods that may be invoked through external RPC calls.
```

### Worked examples (shape only; placeholders, not real findings)

```markdown
<module>
- <module> | models/<file>.py#L<start>-L<end> (def _<helper>)
  - Reasoning: Nothing calls it in Python, views, templates or tests. Its <n>
    callers were checks in controllers/<file>.py, all removed in <hash>
    ("<commit title>").

- <module> | models/<file>.py#L<start>-L<end> (def action_<name>)
  - Reasoning: It has never been used. <hash> added it together with a
    button, but that button calls name="<other_method>". The other
    action_<name> hits belong to unrelated models. It's a public
    method, so external RPC callers can't be ruled out.

<other_module>
- <other_module> | models/<file>.py#L<start>-L<end> (def <method>)
  - Reasoning: Only tests call it: <n> calls across <k> files in
    <other_module> and its bridge modules.
    <hash> ("<commit title>") replaced the UI entry point with another flow,
    which calls <other_method> directly.
    The tests could call <other_method>(...) instead.

- <other_module> | models/<file>.py#L<start>-L<end> (def action_<name>)
  - Reasoning: Only tests call it (tests/test_<name>.py:<line>,
    <bridge_module>/tests/test_<name>.py:<line>). Its two
    view buttons were removed in <hash>, a follow-up fix that does not
    mention them. Ask the author whether removing the buttons was intended.
```
