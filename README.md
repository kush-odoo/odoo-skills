# Odoo skills

Six agent skills for day-to-day Odoo development: bug analysis, dead-code
cleanup, senior review, "prove it" habits, Owl 3 migration specs, and a domain expert for the services apps. They
sit on top of the official Odoo skills that ship in the `odoo` repo
(`odoo/skills/`: `odoo-git`, `odoo-guidelines`, `odoo-review`,
`odoo-security`, `odoo-web-guidelines`). For tests they rely on the two
skills of [odoo-test-guideline](https://github.com/kush-odoo/odoo-test-guideline):
`odoo-test-guideline` (whether to test and at which level) and `odoo-test-check`
(checks the changed tests, finds the ones to merge or drop).

A guided tour of the skills, how to write your own, and day-to-day Claude Code
tips: <https://kush-odoo.github.io/odoo-skills/> (source: `docs/index.html`).

Skills follow the open [Agent Skills](https://agentskills.io) format: a
folder with a `SKILL.md`. They work in Claude Code and in any harness that
reads that format.

## The skills

| Skill | What it does | Try it with |
| --- | --- | --- |
| [`odoo-bug-analysis`](skills/odoo-bug-analysis/SKILL.md) | Is a reported bug real, what is the root cause, which version brought it, is it fixed and in which commit on each branch. Also lists related bugs a fix could miss, and debugs a value step by step at runtime. | "Here is the ticket and traceback. Does this bug exist on 18.0 and master, and what is the root cause?" |
| [`odoo-code-cleanup`](skills/odoo-code-cleanup/SKILL.md) | Finds dead methods, overrides, `patch()` members, routes and registry entries, then obsolete lines inside live code (always-true guards, stale version gates, unused props, SCSS rules). Ships scanners for Python, XML, Owl templates and SCSS. | "Find dead code in `helpdesk` and the modules that depend on it." |
| [`odoo-senior-dev`](skills/odoo-senior-dev/SKILL.md) | Habits for implementing and fixing: prove it with a command before saying done, write the regression test first and show it fails without the fix (the test level comes from `odoo-test-guideline`), test invariants, check findings for false positives, measure before optimizing. | Loads on its own while fixing; or "Is this test actually proving the fix?" |
| [`odoo-review-plus`](skills/odoo-review-plus/SKILL.md) | The design questions a senior reviewer asks after the house-rule review: is it hacky or overkill, can it reuse something, does it belong in this task, will it forward-port. Also triages PR review comments into fix / counter / answer and drafts replies. Bundles ast-grep rules for Odoo. | "Senior review of my branch against master." or "Here are the review comments on PR 123456, which ones are right?" |
| [`odoo-service-scope`](skills/odoo-service-scope/SKILL.md) | Domain expert for the services scope (enterprise 20.0 and master): Planning, Field Service on shifts, Helpdesk, Timesheets, Project enterprise and their 63 bridge modules. One guide per sub-scope with the flows, invariants, the traps that keep producing bugs, what else to check when you change something and which tests to run. Its scripts relearn the scope from the current code: module and override map, a digest of what every test and tour checks, fix history by theme, and a drift check that confirms every name a guide uses still exists. | "Planning users without HR rights get an AccessError on Publish & Send." or "Which tests do I run after changing allocated hours?" |
| [`owl2-to-owl3-migration-architect`](skills/owl2-to-owl3-migration-architect/SKILL.md) | Audits a module's `static/src` and writes an Owl 3 migration spec with `file:line` pointers: services to plugins, `useState` to signals and computed, lifecycle and props changes. | "Audit `planning/static/src` and write the Owl 3 migration spec." |

## Install

The skills reference each other, the official Odoo skills and the test
skills, so install all of them together.

Claude Code, for you in every project:

```sh
git clone https://github.com/kush-odoo/odoo-skills.git ~/src/odoo-skills
mkdir -p ~/.claude/skills
ln -s ~/src/odoo-skills/skills/* ~/.claude/skills/
# the test skills
git clone https://github.com/kush-odoo/odoo-test-guideline.git ~/src/odoo-test-guideline
ln -s ~/src/odoo-test-guideline/skills/* ~/.claude/skills/
# the official Odoo skills, from your odoo checkout
ln -s <path to odoo>/skills/odoo-* ~/.claude/skills/
```

Only for one project: link them into `<project>/.claude/skills/` instead.
Other harnesses usually read `.agents/skills/` at the root of the folder you
launch them from; see their docs. Restart the session after installing.
`git pull` in the clone updates them.

Optional tools some steps use: [ripgrep](https://github.com/BurntSushi/ripgrep),
[ast-grep](https://ast-grep.github.io) (`pip install ast-grep-cli`; call it
`ast-grep`, never `sg`, which is `newgrp` on Linux) and Python 3.10+ for the
scanner scripts.

## Using them

You do not call a skill by name. The agent sees each skill's `description`
and loads the skill when your request matches it. You can still force one:
type `/odoo-code-cleanup` in Claude Code, or say "use the odoo-bug-analysis
skill".

All the skills work read-only by default: they investigate and report, and
edit or commit only when you ask.

## Make your own

A skill is a folder with a `SKILL.md`:

```markdown
---
name: my-skill
description: What it does, and when to use it (the words people will type).
---

# My skill

The instructions the agent follows once the skill is loaded.
```

- `description` decides when the skill loads: name what it does and the
  requests that should trigger it.
- Keep `SKILL.md` short. Put long material in files next to it
  (`references/`, `scripts/`, one `GUIDE.md` per mode) and say in
  `SKILL.md` when to read each one: the agent only opens them when needed.
- Write rules a reviewer can check with yes or no, and say what to do
  instead of only what not to do.
- Point to the skill that owns a rule instead of repeating it.
- Test it: write ten requests that should trigger it and five that should
  not, run them, fix the description or the steps where it goes wrong.

## Contributing

Issues and pull requests are welcome: a rule that misfired, a false
positive a scanner keeps reporting, a missing Odoo version difference.
