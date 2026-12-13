# Dependency updates

Dependabot proposes most version updates. Pins that it cannot update, listed
below, stay manual. The [Dependabot decision](../decisions/20261205-dependabot-version-updates.md)
records the choices. `make audit` reports advisories in the lockfiles, as
[build, test, and generate](../reference/build-test-generate.md#dependency-audit)
describes.

## Dependabot pull requests

[dependabot.yml](../../.github/dependabot.yml) covers Cargo, npm, the Python
tooling lock, the GitHub Actions pins, and the Dockerfile base images.

- **Schedule.** The `dependencies` group runs monthly, on the first day of the
  month, and holds the only schedule. A merge that changes `dependabot.yml`
  also starts a run at once. A version update must
  be at least seven days old before Dependabot proposes it. The cooldown does
  not apply to security updates, so those can propose a release of any age.
- **Combined pull request.** Every entry joins the `dependencies`
  multi-ecosystem group with `patterns: ['*']`, so a run opens at most one
  version update pull request for all five ecosystems, major updates included.
  Its title names the group and its branch starts with
  `dependabot/dependencies-`. One update that fails holds the whole pull
  request. Fix it on the branch, as the bullets below describe. When it
  cannot merge, hold it back with an `ignore` rule and its reason in
  `dependabot.yml`, add it to the manual pins below, and merge that change,
  which starts a new run. GitHub's documentation does not say whether a
  digest-only update of a tag, such as a new build of a Debian codename image,
  joins the group, so one may still arrive alone, as one pull request per
  directory. Labels added by hand do not carry over to a pull request that
  Dependabot recreates.
- **Security updates.** They stay outside the combined group. With Dependabot
  security updates turned on in the repository settings, they come as soon as
  an advisory appears, grouped per ecosystem by each entry's `security` group.
  Docker images and actions pinned by commit get no security updates, so their
  fixes arrive only in the combined pull request.
- **Transitive packages.** Version updates propose direct dependencies only,
  and they never edit an `overrides` entry. A transitive package moves only
  with a security update or a lock refresh, so an advisory in one can outlast
  the monthly run.
- **Guards.** A Dependabot pull request that changes only dependency files needs
  no `Decision:` line and may exceed the word limit, because its description
  holds the upstream release notes. The
  [PR context guards](../reference/ci-cd.md#pr-context-guards) list those files.
- **Changelog.** The group and every entry in `dependabot.yml` set
  `skip-changelog`, so
  version updates add no changelog file and make no version. `labels:` replaces
  Dependabot's defaults, so each entry restates `dependencies` and its
  ecosystem label. The combined pull request may show only one ecosystem label.
  A security update gets its entry's labels. When it, or an update inside
  the combined pull request, fixes an
  advisory, the maintainer removes `skip-changelog` and pushes a `.patch.md`
  file named after the branch, as [versioning](../reference/versioning.md#changelog-files)
  describes. That file is not a dependency file, so the pull request then also
  needs a `Decision:` line and a description within the word limit.
  Dependabot applies labels only when it opens or recreates a pull request.
- **Preact.** `package.json` lists Preact as a development dependency, but it
  ships in the browser bundle. Its updates arrive inside the combined pull
  request with `skip-changelog`, and the title does not name them, so the
  maintainer checks the update list of each combined pull request for
  `preact`. One that holds a Preact update is treated like an advisory fix:
  remove the label and push a `.patch.md` file. The whole pull request then
  needs a `Decision:` line and a description within the word limit.
- **Review.** The maintainer reviews and approves these pull requests, because
  Dependabot is the author. CodeRabbit skips pull requests that bots open, and
  Kodus ignores the dependency files they change. After the maintainer pushes
  to a Dependabot branch, someone other than the author of that push reviews
  it. Every check runs, because Dependabot pull requests are not drafts. The
  [review bots decision](../decisions/20261208-review-bots.md) records this.
  A combined pull request can change workflow pins, so the review reads every
  hunk under `.github/workflows/`.
- **Stuck runs.** `@dependabot recreate` sometimes runs no job and posts no
  reply. When a pull request shows no runs of the required checks, or keeps
  runs that failed before an [Actions policy](../reference/ci-cd.md#actions-policy)
  change, the owner closes and reopens it. That starts both workflows on the
  same head and keeps the branch.
- **Coupled pins.** A Dockerfile base image update can need a newer Debian
  snapshot when an apt package needs an exact version of a base package. Push
  the snapshot change to the Dependabot branch. Dependabot then stops rebasing
  that pull request.
- **Python lock.** `requirements.txt` is a flat hashed lock without resolver
  input. When an update needs a new transitive package, the tooling image
  build fails. Add the missing package with the
  [refresh command](../coding/linting-and-formatting.md#refreshing-the-python-lock)
  and push the lock to the Dependabot branch.
- **Code fixes.** When an update needs a code change to build or pass its
  tests, push the fix to the Dependabot branch. The maintainer removes
  `skip-changelog`. Then a `.patch.md` file named after the branch, as
  [versioning](../reference/versioning.md#changelog-files) describes, is
  pushed, and the description is replaced with one that has a `Decision:`
  line and stays within the word limit. The changelog file is not a dependency
  file, so the guard exemption ends with it, even when the fix itself changes
  only dependency files such as a `Dockerfile`. Dependabot then stops rebasing
  the pull request. Pull request 81 is an example, and the
  [code fix decision](../decisions/20261209-dependabot-code-fixes.md) records
  this.
- **Coverage test.** `automation/repository/tests/dependabot_coverage_tests.py`
  fails when a digest-pinned Dockerfile directory or a lockfile is missing
  from `dependabot.yml`, when an entry leaves the `dependencies` group, changes
  or loses its cooldown, loses its `security` group, or sets a key that belongs
  to the group, when an ignored dependency is missing from the manual
  pins below, when the `typescript` rule stops ignoring minor or major
  updates, or when a file Dependabot edits, including any `requirements*.txt`,
  would lose the guard exemption.

## Manual pins

Check these when the monthly Dependabot pull request arrives, and when an
upstream security advisory names one of them.

- **Thunderbird.** The extended support release (ESR) archive URL and its SHA-512 in
  `deploy/thunderbird/Dockerfile`. Watch Mozilla's ESR releases. A bump needs
  `make acceptance-mail` and `make acceptance-browsing` against the new build,
  and an update of the [compatibility matrix](../reference/mail-api-compatibility.md)
  with the version, build ID, source stamp, and any changed behavior. A
  behavior change also needs a decision record.
- **noVNC.** The release tarball URL and its SHA-256 in
  `deploy/thunderbird/Dockerfile`.
- **Debian snapshot.** The `snapshot.debian.org` date in the tooling, Raicho,
  and Thunderbird Dockerfiles. Every apt package beyond the base image comes
  from it, so it decides the patch level of Thunderbird's libraries.
- **Release downloads.** typos, actionlint, and OSV-Scanner in
  `automation/tooling/Dockerfile`, each an `ADD --checksum` URL.
- **Rust.** Dependabot ignores the `rust` image. Bump its tag and digest in the
  tooling and Raicho Dockerfiles together with the channel in
  `rust-toolchain.toml`. Docker pulls by digest when both are given, so a tag
  change alone keeps the old image.
- **Ruff.** Dependabot ignores the `astral-sh/ruff` image from `ghcr.io`. Bump
  its tag and digest together with `required-version` in `pyproject.toml`.
- **Python minor versions.** Dependabot proposes only patch updates of the
  `python` image. A new minor version also needs the requirement wheels locked
  again, as [linting and formatting](../coding/linting-and-formatting.md#versions-and-updates)
  describes.
- **Node.js long-term support.** Dependabot proposes no major updates of the
  `node` image, because odd majors are not long-term support releases. Move the
  tooling, Raicho, and Thunderbird Dockerfiles to the next even major together.
- **Nginx stable branch.** Dependabot proposes only patch updates of the
  `nginx` image, because odd minor versions are mainline releases. Move the
  gateway to the next even minor version by hand.
- **TypeScript minor and major versions.** Dependabot proposes only patch
  updates of `typescript`. typescript-eslint 8 accepts only TypeScript below
  6.1, so a 6.1 minor update would fail `npm ci` and hold the combined pull
  request. Move to the next minor version by hand once the typescript-eslint
  range in `package-lock.json` allows it. TypeScript 7 drops the root compiler
  API that `protocol/generator/standalone_validator.mjs` and typescript-eslint
  use. Move to the next major by hand once both work with it.
- **GreenMail.** The image digest in `mailprobe/compose.yaml` and
  `automation/acceptance/browsing/compose.browsing.yaml`. `dependabot.yml` has
  no `docker-compose` entry, because the compatibility matrix records the
  tested digest and a bump reruns the experiment.

## Open follow-ups

- **First combined runs.** No run has used the `dependencies` group yet, and
  GitHub's documentation does not say how `cooldown` and `ignore` act inside
  it or that security updates stay outside it. Check the Dependabot tab for a
  configuration error after the merge. Check the first combined pull request
  for `skip-changelog`, an ignored dependency, and a release younger than
  seven days, and the next security update for its own pull request per
  ecosystem. The cooldown counts as confirmed only when a run leaves out a
  release that was under seven days old. Check too that a run after a merged
  `ignore` rule updates the
  open combined pull request, and that a digest-only image update still
  arrives. Correct this runbook from what they show.
- **Image scan.** Neither `make audit` nor Dependabot sees the Debian packages
  inside the images. An `osv-scanner scan image` step would.
- **Thunderbird version check.** Nothing reports a newer Thunderbird ESR. A
  scheduled check against Mozilla's product details would.
