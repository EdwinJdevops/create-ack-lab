# Validation checkpoint: 11 December 2026

Starting lab commit: `78e1eae9f9297c2e9d096d9ce34c2a1a7b7f1086`.
Attribution is recorded in [PROVENANCE.md](PROVENANCE.md).

## Executed clean source build

[Hosted run 48628083723](https://github.com/EdwinJdevops/create-ack-lab/actions/runs/48628083723)
completed both the source build and fresh-runner artifact readback. The source
was clean provider revision `735590c0d4c328ab3502127c07a5e7c229769733`.
Target: `./cmd/provider/dynamodb`; Go 1.27.1; debug metadata suppressed with
the recorded flags. All 87 dependency batches and the link completed.

| Measurement | Value |
|---|---|
| Recorder command interval, UTC | 10 December 19:26:25.149558–20:25:50.453861 |
| Recorder command duration | 3565.304303 seconds |
| Executable bytes | 1,075,568,903 |
| Executable SHA-256 | `518f46c6b38a46218de33a43ec4de13cc203609c5911f0b6d99721efb29733f2` |
| Bundle SHA-256 | `4537569b2ab46c3aa7920ce7895fb3d4558e8b3d99e3579b3cc6c6d38253de9a` |
| Fresh-runner hash verification | Passed, 10 December 20:26:39 UTC |
| Temporary cache key | `create-ack-base-735590c0-go1.27.1-nodwarf-48628083723` |

The bundle is held in an evictible Actions cache, not permanent artifact
storage. The successful readback proves that runner received the measured
executable. It does not prove provider behavior, reproducible compilation,
independent operator reproduction or permanent binary retention.

[Raw job logs and checksums](evidence/source-cohorts-20261211/hosted-base-build)
are preserved. JSON files labelled `derived` were decoded from timestamped
job logs; they are not reconstructed original archive bytes. Previous failed
build records remain unchanged.

## Upstream revision change

[PR #2265](https://github.com/crossplane-contrib/provider-upjet-aws/pull/2265)
was open, unmerged and reported mergeable when rechecked on 11 December.
Head: `781cecebd6f7c4d111c47b2c95fae8af8f833ff1`.
Base: `eb4d9c2f0dceaca809d42203dd7533b266e5b5ce`.

The PR now contains generated controllers and `HasDeterministicIdentity`,
which inspects Terraform framework/SDK identity schemas. The author's build,
test and classification claims are upstream reports, not results executed
by this lab. The [retrieved metadata](evidence/source-cohorts-20261211/upstream-pr-2265.json)
records that distinction. Comparing this head only with v2.9.0 would not
isolate the patch from changes in its newer base.

## Harness corrections and bounded review

The DynamoDB verifier now rejects missing or reordered baseline journals,
proxy errors, nonempty raw cleanup inventory, stale baseline reconciliation
conditions, unknown scenarios, missing conflicting-fixture records and
mismatched no-commit or withheld-response attribution. Added tests exercise
rejection using explicitly synthetic fixtures. These are correctness defects
in the evidence checker; no production Crossplane vulnerability is claimed.

Local checks passed: 29 native harness unit tests, seven reference tests,
byte-identical reference replay, Python compilation and whitespace checks.

The review covers the changed checker, execution wrapper and workflow trust
boundaries: pinned executable and component digests; no arbitrary archive
extraction for the executable; hash-locked emulator dependencies; separate
network namespace; synthetic credentials; read-only repository permissions;
no persistent checkout credentials; no cloud provisioning; bounded runtime;
baseline verification before faults; evidence retention on failure.

A managed security-scan service was not available among the discovered
tools, and its shared runtime instructions could not be loaded. No managed
scan completion or vulnerability-free certification is claimed. This manual
review does not audit the complete upstream dependency tree or establish
production performance, availability or security.

## Remaining gates

| Gate | Evidence required |
|---|---|
| Native DynamoDB baseline | Actual clean-source executable creates, observes and deletes the intended table; independent inventory and checker agree. |
| Current patch comparison | Verify regenerated configuration and identity classes; build current patch and exact base with matched dependencies and flags. |
| Fault matrix | Separately prove committed pending update, no external commit, committed external create, modeled stale observation, conflicting resource and assigned-ID behavior. Reject unproven boundaries. |
| Full deployment | Genuine Crossplane core/provider package deployment; existing native processes do not satisfy this requirement. |
| Independent reproduction | A separate operator recreates decisive experiments from the documented inputs. |
| Publication | Evidence-backed maintainer report and regression proposal, remaining licensing/governance checks and explicit approval before upstream submission. |

The newly prepared hosted DynamoDB workflow restores only the accepted build,
verifies every archived member and executable hash, installs the recorded
emulator lock and runs baselines before faults. Its presence is not evidence
of a successful execution; the run outcome must be added separately.

## First hosted native attempt: isolation prerequisite rejected

[Run 48726819751](https://github.com/EdwinJdevops/create-ack-lab/actions/runs/48726819751)
restored the accepted cache but stopped at `unshare`: writing
`/proc/self/uid_map` returned `Operation not permitted`. No API server,
emulator, provider reconciliation or fault scenario ran. The
[job log](evidence/source-cohorts-20261211/hosted-isolation-rejected/job.log)
preserves the failure.

The replacement route uses Docker's `none` network, a nonroot runtime user,
read-only root and input mounts, all capabilities dropped and no new
privileges. It does not change host AppArmor, seccomp or namespace settings.
The harness still requires a distinct network namespace, only loopback and
no external IPv4 route before starting services. A resolved Ubuntu base
digest, local image ID and installed package inventory are recorded. The
APT resolution is not a permanent, hash-locked OS dependency archive.
Compatibility and successful provider behavior remain execution gates.

## Second hosted attempt: native baselines passed, pending trace rejected

[Run 48780464790](https://github.com/EdwinJdevops/create-ack-lab/actions/runs/48780464790)
successfully executed the actual clean-source DynamoDB provider with genuine
API server/etcd and Moto inside the restricted container. Both uninterrupted
and API-proxied baselines passed the raw-record verifier: one create request,
one successful response, one independently inventoried table with the desired
key schema, current Synced condition, stable Ready/binding observation and
empty external inventory after cleanup. All recorded listeners closed and
temporary private state was removed. This closes the native release-source
DynamoDB baseline, not the full Crossplane deployment gate.

The pending-update fault attempt was rejected. It recorded TLS EOF errors
without enough transport context to distinguish watch-client disconnects
from proxy/backend faults. Its manifest is invalid; it is excluded from
accepted recovery findings. The other fault cases were not reached.

The [complete job log](evidence/source-cohorts-20261211/hosted-native-attempt-02/job.log)
is preserved. Files under `decoded` were extracted from the timestamped log
with trailing whitespace normalized; they are analysis copies, not original
archive bytes. Local verification of those baseline copies also passed.

The revised proxy records method, path, transport phase, backend status and
whether the response is an established watch. Only a frontend write failure
of a successful streaming watch can be classified as a watch-client
disconnect. Backend EOF, write-acknowledgment failures, unsuccessful watch
responses and other TLS errors remain fatal. Five synthetic controls test
these distinctions; a fresh actual rerun is still required.

The local 34-test harness run initially failed its synthetic compiler-start
control while `/tmp` had only 1.1 GiB free, below the builder's 2 GiB reserve.
Using a project temporary directory on the filesystem with sufficient space
passed all 34 tests without disabling the reserve. This is an environment
prerequisite, not a provider result.

## Current upstream matched build execution

The new bounded hosted workflow pins Go 1.27.5 using the official download
checksum and exact current upstream base/head revisions. Both revisions have
identical recorded go.mod/go.sum hashes. It builds DynamoDB and KMS for each
cohort with the same flags and dependency cache, invokes the real pinned
Upjet generator for selected controllers, requires byte equality with each
cohort's checked-in output, and runs the patch's helper tests and vet.
Successful executables are eligible for a bounded temporary cache save and
fresh-runner hash readback. Workflow preparation is not build success.

## Full deployment check prepared

The separate full-cluster workflow uses checksum-pinned Kind 0.33.0 and the
official Kubernetes 1.35.8 node-image digest. It installs Crossplane 2.3.3
through the Helm chart and resolves the released AWS family/DynamoDB 2.9.0
package digests before asking the real package manager to install them.
The emulator uses synthetic credentials behind a ClusterIP service.

Acceptance combines current reconciliation, Ready, stable managed-resource
UID/generation and observed table incarnation, exact inventory/schema, and
provider-driven deletion with empty external inventory. The API endpoint
must be loopback-bound. Kubeconfig/client keys are excluded from evidence.
Cleanup refuses a preexisting cluster and deletes only a cluster whose
creation was authorized after checking its absence. Seven synthetic oracle
controls pass. No actual full-deployment result is claimed until the hosted
execution and cleanup records are reviewed. This route does not inject
faults or establish live AWS/production behavior.
