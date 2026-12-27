# Versioning and releases

The integration's sole version source is `custom_components/qcells/manifest.json`.
Home Assistant reads this value from the installed files; it is not derived
from Git tags. A manually copied checkout or an unreleased `main` build can
therefore display the release version even when its code differs from the
published release. Restart Home Assistant after replacing the integration
files. A version shown in HA is not proof that those files came from a release.

## Version policy

Use Home Assistant-style monthly Calendar Versioning: `YYYY.MM.PATCH`, with a
zero-padded month and a zero-based patch counter. The first release in December
2026 is `2026.12.0`; a second release in that month is `2026.12.1`, and a first
release in January 2027 is `2027.01.0`. The manifest omits the `v` prefix; Git
tags include it, for example `v2026.12.0`.

This format communicates the release month without pretending to classify
compatibility. Preserve existing configuration entries, entity identifiers and
stored energy where possible; mark breaking changes prominently in PR and
release notes, and explain and test any migration before release. This project
currently releases only stable versions, not prereleases or build metadata.
Choose the next version deliberately; CI validates the format but does not
calculate or bump it. Do not bump on every PR.

Use squash merges and make the PR title the squash commit subject:
`type(scope)!: Description`, where scope and `!` are optional. Examples:
`feat: Add sensor`, `fix(mqtt): Handle reconnect`, and
`feat!: Change sensor identifiers`. Use `!` for a breaking change and explain
the migration in the PR and release notes. Supported types are `feat`, `fix`,
`perf`, `refactor`, `docs`, `test`, `tests`, `build`, `ci`, `chore`, `style`
and `revert`. `tests` is accepted for consistency with existing history;
prefer `test` for new PRs. CI checks the title, including edits, but does not
enforce squash merging or the final commit message. Review the squash subject
when merging.

## Publish a release

Releases are manual and require repository write access. Do not reuse or move
an existing tag; protect release tags and require the validation checks on
main where repository settings permit. Checks report errors but cannot prevent
tag pushes or releases created outside this workflow.

1. Decide the next version from the changes since the last release. Merge a
   PR updating only the manifest version as appropriate, and ensure the
   resulting `main` commit has passed validation. For the first release, use
   `2026.12.0`.
2. On the exact validated current `main` commit, create and push the matching
   tag, e.g. `git tag v2026.12.0 <main-commit>` then
   `git push origin v2026.12.0`.
   Tag validation also runs on all tag pushes. Resolve any failure before
   proceeding; do not move a tag already in use.
3. Run **Actions > Release** on `main` with that existing tag as input. The
   workflow checks that the tag matches the manifest and points to the
   current main commit, then creates a GitHub release titled with that tag.
   If main has advanced, prepare a new version/tag on the current main
   instead of moving a published tag.
4. GitHub generates release notes from merged PR titles and contributors,
   comparing with the previous release when available; the first release
   covers the available history. Review the generated notes and add clear
   breaking-change and migration details if needed, without changing the
   release's tag or version. PR titles do not calculate the next CalVer value
   automatically.

The workflow refuses a missing or mismatched tag and does not create one.
The release is a snapshot of the tagged files; a manifest version on main
alone is not a release. Tag validation and the release workflow do not guard
against someone bypassing them in GitHub or moving a tag concurrently, so
repository permissions and tag protection remain important.

## First release notes

Draft, to review and update against the exact release snapshot:

> Read-only local integration for the observed Q.HOME COMBINER
> MQTT interface. Includes gateway-reported solar power, estimated cumulative,
> daily, monthly, and yearly solar energy, a direct gateway solar energy meter,
> and synthetic demo mode. The total, month, and year estimates can be partial
> because they only cover production observed since integration setup. Estimates
> omit unknown intervals and are not meter readings. The gateway counter reset
> cadence and any gateway-provided month/year equivalents
> are unverified. One combiner has been tested; its exact model and firmware
> are unknown, and other Qcells devices and APIs are unverified. See the README
> for manual installation, security and measurement limitations.

Add any migration or breaking changes and link to the installation instructions.
Check tags and releases before choosing `2026.12.0` or another unused version;
creating a tag and release is a separate decision from preparing the
integration.
