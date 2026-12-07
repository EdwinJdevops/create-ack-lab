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

## Provider build outcome

The first attempt, 20261207-compact-base-01, was interrupted during dependency
discovery when automatic approval review rejected a checkpoint upload because
the archive contents and external audience were not established. Its initial
save succeeded, but no final build or recorder outcome was written. No success
is inferred from the stale prepared status. Its original records are preserved.

The second attempt, 20261207-compact-base-02, uses local-only checkpoints and
performs no upload. Separate approval was requested for exporting reviewed
checkpoints to the user's private saved files. Until that approval arrives,
the local run does not establish durable off-host preservation.

This bounded provider run has been started. Its outcome must be read from the
final recorder and build records; this sentence is not a success claim.
