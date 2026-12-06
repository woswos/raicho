# Documentation organisation

Each rule has one canonical topic document. Cross-link instead of copying rules.
Write every document by the [prose rules](../coding/coding-standards.md#comments-and-prose).
[AGENTS.md](../../AGENTS.md) contains only introductory and document-loading text.
It `@`-loads the always-on documents and names the task-specific documents
without loading them.

## Categories

- `docs/contributing/`: contributor and agent working agreements and project invariants.
- `docs/reference/`: evergreen project structure, tools, and architecture.
- `docs/coding/`: engineering principles and concrete coding and formatting conventions.
- `docs/planning/active/`: in-flight staged plans.
- `docs/planning/done/`: completed plans, moved with their final implementation.
- `docs/decisions/`: durable [decision records](../decisions/README.md).
- `docs/operations/`: operational procedures and runbooks.
- `docs/raicho/`: customer-facing content, created when first needed.
- `assets/brand/`: existing identity sources, provenance, and visual guidance.

Use `write-evergreen-doc` for reference documents. Its structure is introduction,
see-also links, principles or decisions, then necessary details. For systems in
transition, state current behavior, target behavior, and migration status with a
link to the plan. Runbooks explain when to use them, steps, and verification.

Keep reference documents evergreen. Describe current behavior and link to plans
for targets, without dated run results, stage numbers, pull request numbers, or
words such as "now" and "currently". Record dated evidence in an evidence section
of the relevant plan, or in a decision record.

## Naming

Use lowercase `kebab-slug.md` filenames. Plans and ADRs use a `YYYYMMDD-` creation
or acceptance date prefix. `README.md`, `CHANGELOG.md`, `AGENTS.md`, `LICENSE.md`,
and skill entry points named `SKILL.md` retain their canonical names.
`template.md` is allowed in planning and decision directories. Files in
`changelog/` are named after branches, as
[versioning](../reference/versioning.md#changelog-files) describes.

GitHub requires its own template directory conventions. Existing third-party
font license and provenance filenames remain intact. The naming guard covers
Markdown under `docs/`, including tracked paths that are missing from the
worktree. Dated plans must be directly in `active/` or `done/`. Dated
decision records must be directly in `docs/decisions/`. Historical and vendor
artifacts are outside this guard.

## Skills

Keep one canonical copy directly at `.agents/skills/<name>/SKILL.md`. Skills are flat, with no grouping
subdirectories or auxiliary files. Frontmatter contains an exact `name` and a
non-empty single-line `description`. Use plain or quoted single-line YAML scalars
that YAML reads as strings, so `yes`, `1e3`, or a date needs quotes. The
frontmatter is a plain block mapping with plain `name:` and `description:` keys at
the left margin and no `...` end marker. Keep each value on its key's line,
without anchors, tags, escaped control characters, or a trailing comment.
Skill names use lowercase kebab-case: letters and digits in words separated by
one hyphen, such as `write-plan-doc` and `execute-plan-stage`. The frontmatter
`name` equals the directory name. The skill guard under `make lint-repo`
enforces both, and the directory guard applies the same pattern. Group related
names with prefixes.

## Maintenance

Documentation scope and completion checks are part of the
[implementation workflow](workflow.md#documentation-with-implementation).
Broken links and instructions that contradict the repository are defects.
`make lint-repo` checks relative links, and anchors on Markdown targets, within
the [scope of the link guard](../coding/linting-and-formatting.md#scope-and-enforcement). Use
`execute-doc-housekeeping` to reconcile the rest. ADR lifecycle rules live in the
[decision guide](../decisions/README.md).
