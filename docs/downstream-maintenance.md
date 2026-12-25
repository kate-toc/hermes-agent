# Maintaining the kate-toc Hermes fork

Start work on **`kate/develop`**, not `main`. This tree targets upstream
[`v1.1.1`](https://github.com/NousResearch/hermes-agent/releases/tag/v1.1.1)
(`4f19896848cf7d09d934ec99c12f1c2e6c7de6ec`). The release branch carries
`kate/develop` at `8f0f7699f085098b27833453122291f2693c6c79` from v1.1.0.
The branch alone does not change the adopted base or the deployed image.

## Branches and daily work

| Branch | What belongs here | How it moves |
| --- | --- | --- |
| `main` | Unmodified `NousResearch/hermes-agent:main` | Fast-forward only. Stop on divergence. |
| `kate/develop` (default) | Adopted stable source plus reviewed downstream work | Feature, fix and stable-upgrade PRs. Never merge rolling `main` or `kate/next` here. |
| `kate/next` | Compatibility snapshot combining `main` and `kate/develop` | Refresh for testing only. Never publish, deploy or base a feature on it. |

These are the three ongoing branches. Older `kate/stable-*` and `kate/candidate-*`
refs are historical, not release selectors. There is no moving `kate/stable` branch.

1. Fetch `origin` (the fork). Start `feature/<topic>` or `fix/<topic>` from
   `origin/kate/develop`. Keep the change and its regression tests together.
2. Explicitly target `kate-toc/hermes-agent:kate/develop` in the PR, not the
   parent repository. Review and test the resulting change before merging.
3. Retire the topic branch after verifying inclusion. Ship on the current base
   whenever needed; there is no need to wait for another upstream tag.

## Refreshing the compatibility snapshot

Refreshes are manual. No periodic sync is configured by this migration.

1. Fetch the exact upstream `main` SHA. Verify the fork's `main` is its ancestor,
   fast-forward the fork without force, and read back the published SHA.
2. For the first snapshot, start at that `main` and merge `kate/develop` without
   squashing. For subsequent snapshots, merge the new `main` and `kate/develop`
   tips into `kate/next` in a clean checkout. Do not rewrite shared history.
3. Resolve compatibility conflicts only on `kate/next`. Check that both input
   SHAs are ancestors, compare the result to `main`, and run the affected tests.
   Record any failures against the exact pair of SHAs. A merge is not a test pass.
4. Port fixes needed on the adopted base through a separate PR to `kate/develop`.
   Do not merge the snapshot back. The release-pinned Docker overlay is not a
   compatibility build of rolling upstream source.

## Adopting a stable release

Use the published **non-prerelease** upstream `vX.Y.Z` tag, not a canary, an
`rc.*` attempt or the current tip of `main`. Verify the tag's peeled commit and
record it here. Keep shipping on the old base until the upgrade is accepted.

1. Start a temporary `kate/release/vX.Y.Z` at the exact upstream release commit.
   Merge the current `kate/develop` tip into it, retaining both parents. This
   carries our changes without cherry-picking upstream development commits or
   rewriting `kate/develop`. Review the diff **against the new tag**.
2. Reconcile the patch list below, including fixes made during preparation.
   Drop a patch only after verifying equivalent upstream behavior. Update the
   base SHA, version, image digest, packaging inputs and regression coverage.
3. Reconcile any newer `kate/develop` work and repeat the release gate. After
   approval, integrate via a history-preserving merge into `kate/develop`, not
   a squash. Verify the release commit's ancestry and tested tree before retiring
   the temporary branch. Never promote `kate/next` as a shortcut.

## Downstream release identity

Use immutable annotated tags **`vX.Y.Z-k.N`** on approved, tested downstream
commits. For example, `v1.1.0-k.1` and `v1.1.0-k.2` share the same upstream
base; the first revision on `v1.1.1` is `v1.1.1-k.1`. Start at 1, increment
numerically and never reuse a tag. Leave upstream `vX.Y.Z` tags untouched.

Select an approved downstream version by its `-k.N` tag and verified GHCR
digest, not generic SemVer precedence (the suffix is prerelease syntax).
The Git tag identifies source; a successful publication identifies the image.
Deploy only by verified digest, under separate approval.

### Automatic Docker builds and GHCR publication

Push one new annotated `v1.1.1-k.N` tag at a time to the fork. The tagged
commit must contain the [workflow](../.github/workflows/downstream.yml), be
on the first-parent history of `kate/develop` after the adopted upstream tag,
and not have a CI-skip marker. Git tags are repository-wide, so the workflow
checks the commit rather than the branch the operator had checked out. Use a
positive revision without leading zeros. When upgrading, update `BASE_VERSION`,
`BASE_SHA` and the Docker overlay together. Never move a tag to retry a build.

The workflow runs regression and Docker integration tests and checks the
Linux/amd64 image against the changed backend Python files. Download
`hermes-linux-amd64-<tag>` from the successful Actions run within seven days.
After extracting the zip, run `sha256sum -c image.tar.zst.sha256` and then
`zstd -dc image.tar.zst | docker load`. The archive includes `image-tag.txt`,
`image-id.txt` and `source-commit.txt`. The image is `hermes-downstream:<tag>`.
The image uses the upstream prebuilt UI. Neither workflow creates a GitHub
Release, builds a Desktop installer or deploys to production.

After a successful downstream tag push build, [Publish downstream Docker
image](../.github/workflows/downstream-ghcr.yml) loads the tested artifact
without rebuilding. It checks the originating run, annotated tag, first-parent
history, archive digest, image ID, platform and source labels. It publishes to
`ghcr.io/kate-toc/hermes-agent` under three immutable names for the same image:

- `v1.1.0-k.1` (example Git tag)
- `1.1.0-k.1` (without the `v`)
- `sha-<full-downstream-commit>` (not the upstream SHA or tag object ID)

Use a distinct commit for each revision:
the version label changes the image, so a second release of the same SHA would
collide with its immutable SHA alias. Existing aliases must match before any
missing ones are pushed. The publisher verifies a common registry digest and
an anonymous pull by digest. It checks the raw manifest bytes against the root
digest and the pulled image ID against the tested artifact. The job summary
links the tested build.

Only then does the publisher advance `ghcr.io/kate-toc/hermes-agent:latest`
to that exact digest and read it back. Poll `latest` for discovery; pin the
verified digest for deployment or rollback. No `stable` alias is published.
The trusted `kate/develop` publisher queues releases together. It compares
`(X, Y, Z, N)` numerically, not by completion time. An older retry can repair
immutable names without rewinding `latest`; a matching digest needs no push.
Only an explicit missing `latest` permits initialization. If the current image
cannot be tied to its downstream version tag, stop and reconcile it. Do not
delete `latest` or write it outside this workflow: the queue protects only
cooperating publishers. For an offline check with Bash, GNU sort, jq and PyYAML,
run `python3 .github/scripts/check-downstream-ghcr.py` (Docker is stubbed).

For public verification, find `Publish downstream build BUILD_ID` in the trusted
`kate/develop` publisher workflow. Require a successful run with successful
`admission`, `publish` and `receipt BUILD_ID TAG SHA sha256:HEX` jobs in the
same attempt. The receipt job name uses single spaces, the original decimal
build run ID, `vX.Y.Z-k.N`, the full lowercase commit (40 hex digits) and the
verified registry root (64 lowercase hex digits), not the image config ID.
Only a successful `latest` readback produces a receipt, including on a matching
retry. Repairing an older release leaves the receipt job skipped. The run title
alone is not proof of promotion.

For recovery within the artifact retention window, run **Publish downstream
Docker image** from `kate/develop` with `build_run` set to the **original
successful tag build run ID**, not the publisher run ID. Check existing aliases
first. Never move the Git tag or rebuild just to repeat publication. A failed
verification can follow a successful push; reconcile all three immutable names
and `latest` before retrying. If `latest` is absent, recover the newest approved
publication first.

For a rehearsal, run **Downstream regression and image** on `kate/develop`
with `release_tag` **empty**. The artifact and image use `sha-<full-commit>`
instead of a tag. This manual build never triggers automatic publication.
A nonempty input is the separate legacy publisher below,
not a way to request a `-k.N` build. Ordinary branch and PR runs do not upload
an image. Archive and bare upstream tags do not trigger downstream builds.

## Local patches

1. Trailing ASCII `:` requests continuation at any length. Existing caller gates
   and the shared two-nudge limit are unchanged. Punctuation is deliberately a
   heuristic: literal answers and requests for input ending in `:` also match.
2. An optional operator provisioner runs before atomic publication of a new profile.
   Third-party provisioning policy lives outside Hermes core.
3. Desktop reconciles live plugin cards with transcript pages (`76454b9749`).
4. Session replay keeps plugin notices separate from user prompts (`8ffa4b0bb5`).

The initial port (`9b62d27ad6`) includes the first two patches and the build
workflow. The [Docker overlay](../Dockerfile.downstream) includes the backend
session changes as well. Desktop reconciliation requires a separate UI build.

The default home's `config.yaml` can opt in:

```yaml
profiles:
  provision_command: ["/absolute/path/to/python", "/absolute/path/to/provision.py"]
  provision_timeout: 60
```

The executable path must be absolute. No shell interpolation occurs. The command
receives schema-1 JSON on stdin with `name`, `staging_home`, `destination_home`,
`default_home` and nullable `source_home`. Its cwd and `HERMES_HOME` point to the
hidden staging directory. It must finish before the timeout (maximum 300 seconds).
Exit zero means provisioned; failure/timeout aborts creation and removes staging.
Output is discarded because provider setup may handle credentials. Do not put
credentials in argv. Existing profiles, imports and renames are not provisioned.

Provisioners must be idempotent. They may leave an external resource after an
interruption; retry should reconcile it, never delete someone else's resource.
Do not start profile services or publish staging inside the command. Use supported
plugin admission for dependencies, not runtime pip installs.

## Release gate

Run downstream CI on standard GitHub-hosted runners with synthetic fixtures,
without model API keys, production state, LAN access or deployment credentials.
Run regression and Docker integration tests, verify the source SHA, install
stamp and image digest, and check affected Desktop behavior. A clean merge
alone is not acceptance. Do not enable upstream publishing or paid runners.

Promotion stays outside public CI. The independent poller verifies the publication
receipt and image identity before deployment. Quiesce writers; verify a protected state
backup; preserve runtime config and secrets; deploy by immutable digest; verify
authentication, tools, supervision and state integrity. Keep the previous image
and compatible backup. Retire startup patching only after verifying the built-in
behavior. Never restore state over live writers.

## v1.1.1 upgrade

Mirror upstream tag object `434000ac3d9fd14eb6ee118aba841528da4fc382` unchanged.
The Linux/amd64 manifest `sha256:0f6a4bb65f7dafe51fdcb42428fb58bdb6d529de59299f2ebf24cb6ec03e11c1`
has a matching install stamp; its legacy marker still reports 1.0.6. Retain the
marker correction and all four patches. The image check covers all seven changed
runtime Python files. Run `python .github/scripts/check-downstream-ghcr.py`
separately with PyYAML and jq; it tests the publisher, not the installed service.
Exercise the upstream native sign-in fix alongside the Desktop checks below.

## v1.1.0 upgrade

Retain all four patches. Replay needs both upstream `TOOL_CALL_UID` and
downstream `PLUGIN_CARD_DISPLAY_KIND`. Desktop's new live assistant matching
does not replace plugin-card matching by plugin and card ID. Run the Desktop
`plugin-card` and `transcript-backfill` tests and typecheck separately.

The upstream Linux/amd64 manifest is pinned in `Dockerfile.downstream`.
Its install stamp identifies v1.1.0, but its legacy image marker reports 1.0.6.
Use the verified stamp's base version for the downstream marker. Release-branch
pushes verify both records and the Python overlay without uploading or publishing.
Before a tag build, verify the fork mirrors the upstream `v1.1.0` tag unchanged.

## Prior v0.23.0 compatibility review

The profile patch preserves upstream initialization, SOUL content, clone vault-key cleanup, and memory-provider notifications. Provisioning runs inside the staging/publication helper before atomic rename. The overlay includes the initialization sibling. The upstream image digest is independently hashed and its install stamp matches the exact release commit/version; its legacy image-provenance version is 0.0.0, so install-stamp identity is authoritative.

Release notes remove legacy browser tools in favor of browser_exec, move MCP serving to the mcp-serve plugin, and add opt-in Webapp/plugin updates/compaction features. Do not enable these or migrate production configuration during preparation. Security notes cover redaction, approval state, URL/A2A checks and unattended shell-hook handling.

## Legacy GHCR publication (2026-11-08)

This describes the [existing workflow](../.github/workflows/downstream.yml),
not instructions for publishing a `-k.N` release. Its manual `release_tag`
input is the exact upstream stable tag (for example `v0.23.1`).
An empty input never publishes; on `kate/develop` it retains a test artifact.
The workflow validates version and upstream ancestry, runs regressions and Docker
integration tests, archives the exact tested linux/amd64 image, then loads it in a
separate publication job. No publication rebuild occurs. The archive is retained
for seven days; GHCR is the durable release artifact.

Images: `ghcr.io/kate-toc/hermes-agent:<upstream-tag>`, the same version without
`v`, and `sha-<full-downstream-commit>`. Version tags are immutable: a differing
existing image fails closed. No moving latest/stable aliases are published.
The GitHub release `downstream/<upstream-tag>` points to our patched commit and
attaches `release.json` with the registry digest, image ID, source and CI run.
Inherited upstream Git tags remain untouched (they identify upstream source,
not the patched downstream image).

Verify GHCR visibility and an anonymous pull by immutable digest before accepting
a release. Never substitute a local Docker image ID for the registry digest.
Image publication is not production promotion; all production gates above remain.

Docker containerd-backed stores may identify the image by its OCI index digest,
not the config digest. Registry verification must support both OCI indexes and
single-image manifests; `docker manifest inspect --verbose` is an array for an
index. Use Buildx's root manifest digest rather than indexing that array as an
object. If publication succeeds but later receipt verification fails, reconcile
registry tags and source identity before retrying. A failed Actions run alone is
not proof that a registry push failed. Rerun only failed publication jobs while
the tested artifact remains available; never rebuild just to repair a receipt.

## v0.23.1 compatibility review

Exact upstream source: 3b421578588243f920886e6fe79a6faa87ea026e. All thin
downstream commits cherry-picked without conflicts. Upstream profile gateway
credential-store scrubbing and memory-provider alias validation are retained.
The pinned upstream image install stamp matches this commit and version.
The plugin catalog cap increases to 16 MiB; config schema is 53. No plugin
or configuration migration or production activation is part of publication.
The canonical release run also performs an anonymous GHCR pull.

## v1.0.3

Provision only on create, after layout and before upstream publish_staging.
Keep racing-create errors, vault cleanup, and import/rename behavior intact.

## v1.0.7

Both patches apply without conflicts. Verify the pinned upstream image's
install stamp before overlaying the downstream files and writing a new stamp.
