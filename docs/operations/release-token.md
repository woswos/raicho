# Release token

The [version workflow](../reference/ci-cd.md#releases) pushes each release
commit and tag to protected `main` with the maintainer's fine-grained token.
Only the maintainer creates, stores, rotates, and revokes it. Never paste the
token into a chat, an issue, a commit, or a command line that lands in shell
history. The [changelog files decision](../decisions/20261206-changelog-files.md)
records why the workflow uses this token and what limits it.

## Create it

Finish these steps before the pull request that adds the version workflow
merges, because that merge is the workflow's first run. If the environment does
not exist then, GitHub creates it without the `main` limit.

1. Check that no repository-level secret of the same name exists. A repository
   secret reaches every workflow on every branch, so delete one if it is there:

   ```bash
   gh secret list --repo woswos/raicho
   gh secret delete RELEASE_TOKEN --repo woswos/raicho
   ```

2. Create the `release` environment and limit its deployment branches to
   `main`: repository Settings → Environments → New environment → Deployment
   branches and tags → Selected branches and tags → add `main`.
   GitHub then refuses the environment, and its token, to runs on any other
   ref, such as those `dependabot[bot]`, `coderabbitai[bot]`, and
   `kody-ai[bot]` start.
3. Create a fine-grained personal access token: GitHub Settings → Developer
   settings → Fine-grained tokens → Generate new token.
   - **Resource owner.** `woswos`.
   - **Expiration.** 90 days.
   - **Repository access.** Only `woswos/raicho`.
   - **Repository permissions.** Contents: read and write. GitHub adds
     Metadata: read on its own. Grant nothing else, Workflows included, so the
     token cannot push a workflow change.
4. Store it in the environment. The command prompts for the value, so it never
   reaches shell history:

   ```bash
   gh secret set RELEASE_TOKEN --repo woswos/raicho --env release
   ```

## First run

The merge that adds the version workflow runs it for the first time. The past
version tags `v0.1.0` to `v0.9.2` must exist by then, each on its original
merge commit, because only tags that `main` contains get a release. Without
`v0.9.2` the fold refuses. An earlier tag that is missing or off `main` gets no
release, and the run does not report it. Once that tag is on its merge commit,
the next run publishes it, after a push to `main` or a manual run of the
workflow on `main`. The first run releases the next version with every waiting
changelog file and publishes a release for each past tag. When `main` moves
after the fold checked it out, the push step pushes nothing, leaves a notice,
and still succeeds. The run for the newer push then releases the version, and when no
such run follows, a manual run of the workflow on `main` does. Check it with
read-only commands:

```bash
gh run list --workflow version.yml --repo woswos/raicho
gh release list --repo woswos/raicho --limit 1000
```

A push rejected by branch protection means the owner's bypass does not cover
the token. The changelog files stay in place. Revoke the token and decide on a
GitHub App with a ruleset bypass instead.

## Refused push

The push job checks the release commit before it uses the token, as
[releases](../reference/ci-cd.md#releases) lists. When a check fails, the job's
error names it and nothing reaches `main`.

- **Waiting files.** The changelog files stay in `changelog/`, and no tag or
  release appears for the version.
- **Cause.** The fold job builds the release commit from `main`'s own files, so
  a refusal of that commit means the fold or the check is wrong. A refused
  section, for example, means the section does not hold exactly the bullets of
  the deleted files.
- **Repair.** Fix the fold or the check in a pull request, with its own
  changelog file. Its merge folds every waiting file into one version.

## Rotate it

Before the expiry, create a new token with the same settings, store it with the
same `gh secret set` command, and revoke the old token in GitHub Settings. An
expired token fails only the push job. The files wait in `changelog/`, and the
next run after the rotation folds them. To fold at once:

```bash
gh workflow run version.yml --repo woswos/raicho --ref main
```

## Revoke it

Revoke the token in GitHub Settings and delete the secret:

```bash
gh secret delete RELEASE_TOKEN --repo woswos/raicho --env release
```

Do this at once after any suspected leak. The token acts as the maintainer and
can push any branch or tag of this repository past review until it is revoked.
