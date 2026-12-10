# Bounded build capacity experiment — 7 December 2026

Implementation and execution: ChatGPT/Codex. This record extends, rather than
replaces, the failed December 4 attempt. Provider recovery and the upstream
patch remain unvalidated by a successful compilation alone.

## Verified prerequisites

- Starting lab commit: 376b00fc633f306966b0bc88ca887296ae999d0f.
- Provider base: 735590c0d4c328ab3502127c07a5e7c229769733; clean checkout.
- Provider go.mod SHA-256:
  19894691db58cf51d54219bc2281ff2142a16f7306eac6f16dc036fe1d1ff980.
- Provider go.sum SHA-256:
  00cb8540266306fae47ba2bdf4e3671cc037ede5343fe24a25ccf111e4ca7769.
- Go 1.27.1 Linux/amd64 archive SHA-256:
  63d339f0da5ab53635a56f2490a7984dfe12dfcff22ad749f63edaf590168445.
- Recovered setup archive: 11 member checksums verified. Recovered stopped-build
  archive: 95 member checksums verified. The latter still records disk-reserve
  failure, exit -15 and unchanged inputs; it is not rewritten as a success.
- AWS Core readback: us-east-1 standard on-demand quota 1 vCPU; account Free and
  Active; all ten returned free-tier-eligible types have 2 default vCPUs.
  No account-plan change or new cloud provisioning was performed. The first
  official endpoint required authentication; the connected Core route succeeded.
  Selected response extracts omit account identifiers and credit balances.

## Material change from the failed attempt

The new build keeps the provider source and module graph unchanged. It places
downloaded modules on /tmp, a separate 4.9 GiB memory-backed filesystem, and
uses -gcflags=all=-dwarf=false plus final-link -ldflags="-s -w". Cache warming
and final compilation use the same compiler settings. The compiled Go cache
and temporary compiler outputs remain on disk.

These are experimental storage reductions, not measured guarantees that the
whole provider will fit. The memory-backed cache consumes RAM; the initial host
reported 9.7 GiB RAM and no swap. Module download failure or memory exhaustion
must remain a failed or interrupted result. The compiler's GOMEMLIMIT is not a
process-wide memory cap.

Any matched base/patched cohort must use these same flags and toolchain.
Differences against the prior published executable cannot all be attributed
to the upstream patch.

The run has a 5,400-second command deadline, a 2 GiB disk reserve, and local
checkpoints every 180 seconds. It refuses to overwrite a binary. On successful
compilation, --bundle-binary adds a gzip artifact to the checkpoint only after
its decompressed SHA-256 matches the executable. A saved checkpoint without a
successful build record is not a completed build.

A real pinned-Go smoke execution compiled an explicitly synthetic small program
using both new options, verified the module-cache location, found no .debug_info
section, executed the program, and verified its compressed artifact. This is
a build-option control, not Crossplane integration evidence. Its raw records
are retained separately from the provider attempt.

## Open-source scope and CNCF readiness

The repository previously lacked a top-level license. The original lab harness
now uses Apache-2.0. Retained upstream snapshots and dependencies keep their
own licenses and notices; the provider NOTICE identifies additional licenses.
Adding a license does not complete a dependency-license review.

No CNCF acceptance, certification, governance review, adoption or maintainer
endorsement is claimed. The current research objective remains a reproducible
Crossplane regression contribution. A standalone CNCF application requires a
separate, justified project scope and review against the then-current criteria.
Relevant official sources inspected on December 7:

- https://github.com/cncf/sandbox/blob/main/README.md
- https://github.com/cncf/toc/blob/main/process/README.md

No application or upstream publication was submitted.

December 10 readiness check against the current Sandbox README: the project
does not yet have a MAINTAINERS file with the required identity and employer
columns, the dependency-license review is incomplete, and a reusable project
scope distinct from the current focused research study has not been established.
These remain admission gaps. The Apache-2.0 addition is on this development
branch; it does not by itself complete CNCF eligibility. TOC approval and a
signed contribution agreement are separate acceptance steps.

## Provider build outcome

The first attempt, 20261207-compact-base-01, was interrupted during dependency
discovery when automatic approval review rejected a checkpoint upload because
the archive contents and external audience were not established. Its initial
save succeeded, but no final build or recorder outcome was written. No success
is inferred from the stale prepared status. Its original records are preserved.

The second attempt, 20261207-compact-base-02, used local-only checkpoints. On
December 10 there was no execution session, final recorder record or provider
binary. The last retained live build stage was warm-0024. The final available
checkpoint archive retained earlier stages and passed all 57 member checksums.
It is an incomplete run, not a successful or still-running build. Its precise
termination cause cannot be established from these records.

The memory-backed module cache was absent on December 10; the compiled Go cache
retained approximately 2.5 GiB. All 15,639 regular files extracted from the pinned
Go archive matched their archive member hashes, and the provider checkout and
dependency-manifest hashes still matched the pinned base. The 22 harness
controls passed again.

A new run, 20261210-compact-base-01, was started with the same compiler flags,
deadline and disk reserve, reusing the retained compiled cache and reacquiring
modules in a new memory-backed directory. No outcome is claimed before its
final records exist. The user subsequently approved private checkpoint saves.
The first reviewed checkpoint and a later replacement were saved successfully
under the same file identity; these are running checkpoints, not completed builds.

The December 10 local run subsequently failed at the 2 GiB disk reserve during
warm-0053. Its final outer record reports exit 1, unchanged inputs and failure
`minimum free disk reserve reached`; the inner record reports `received SIGTERM`
and explicitly marks the build failed or interrupted. No provider link or
executable was produced. The final archive passed all 121 member hashes and was
saved as a separate version, SHA-256
428c1897d17c046306525363c7615119a1dcba103b38178a98f1a9edce501e9d.
This is a measured capacity failure, not a successful build or a provider defect.

## Executed GitHub runner capacity preflight — December 10

The repository was verified public. A five-minute, read-only workflow was then
executed on the standard ubuntu-24.04 runner; run 48505277184 and job
149009453507 completed successfully. No provider compilation or fault experiment
was part of this job. No artifact upload, secret use or account-plan change was
introduced by the preflight.

The actual job reported 4 CPUs, MemTotal 16,367,492 KiB and 91,018,960,896 bytes
free on the workspace filesystem (about 84.8 GiB), with runner image version
20261129.29.1. These are observations from this particular allocation, not a
promise about future allocations. GitHub documents a lower storage specification
for standard runners; every build job still needs its own capacity check.

Raw job logs and the JSON extracted from them are retained under
evidence/source-cohorts-20261210/github-runner-preflight. The run is visible at:
https://github.com/EdwinJdevops/create-ack-lab/actions/runs/48505277184.

GitHub documents standard hosted runner compute as free for public repositories.
Artifact storage has separate billing terms and is not claimed free here. No
larger paid runner or paid storage allocation was requested.
https://docs.github.com/en/actions/reference/runners/github-hosted-runners
https://docs.github.com/en/billing/concepts/product-billing/github-actions

This establishes an executed capacity route worth using if the local build
cannot finish. It does not close the successful-build or independent-reproduction
gates; the same operator launched the preflight.

## Hosted build execution

The hosted source-build workflow uses the measured standard runner route. It
checks the current allocation for at least 32 GiB free disk. It reads current
cache usage before compiling and immediately before saving. The configured
startup ceiling is 4 GiB already used; the pre-save ceiling is 8 GiB including
the new bundle, below the documented 10 GiB included allowance. The usage API
refreshes approximately every five minutes, so these checks retain headroom
and do not constitute an account-wide billing audit. No cache policy is changed.
It pins the Go archive, provider base and dependency manifests, records a bounded
90-minute compilation, and validates a compressed executable bundle before any
cache write. The cache payload is capped at 2 GiB. A separate fresh-runner job
must restore it and match both bundle and decompressed executable hashes.

This is an evictible build cache for subsequent integration work, not permanent
evidence retention or independent human reproduction. No artifact-storage quota
or paid runner is used, and no account cache limit is changed. Until the actual
build and readback jobs finish successfully, the source-build gate remains open.

The first hosted attempt, run 48626191367, failed before compiler setup. The
authenticated GET of /actions/cache/storage-limit returned HTTP 402 Payment
Required. Compilation, cache writing and readback were all skipped. No response
body explaining that restriction was retained. The compute runner itself did
start successfully. The correction uses the separately documented basic
/actions/cache/usage endpoint with the same read credentials and keeps both
budget checks. It does not retry the restricted operation without credentials
or change a billing plan. The corrected authenticated read subsequently passed
in preflight run 48627302416, reporting zero active caches and zero cached bytes.
That allocation reported 4 CPUs and approximately 88 GiB free disk. Both the
preflight and existing controls passed on the correction's source head. This
validates the basic usage read, not a completed compilation or cache write.
