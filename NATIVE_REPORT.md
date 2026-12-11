# create-ack-lab: native KMS execution checkpoint

3 December 2026. Engineering execution and report: ChatGPT/Codex.

December 4 continuation: see [MATCHED_RESEARCH.md](MATCHED_RESEARCH.md) for the
staged source-build attempt, executed DynamoDB emulator prerequisite and explicit
separation of prepared tools from accepted provider results.

## Accepted, scoped finding

The published KMS provider executable produced an additional external key after its first CreateKey committed, the successful response was withheld, and the provider process was killed and restarted. The managed resource then bound to the second key. Independent emulator inventory still showed the original key enabled and unbound.

The raw-record verifier accepted two fresh fault executions, their uninterrupted prerequisite, component identities, operation ordering, matching creation parameters, unchanged managed-resource UID and cleanup. Both showed the same extra-key outcome. These are same-author repetitions, not independent human reproduction.

This finding applies to the actual published provider/runtime binary with Moto under the recorded schedule. It does not establish live AWS behavior, global novelty, a clean upstream source-build result or a regression introduced by the proposed deterministic-name patch.

## Executed results

| Case | Create attempts | Successful responses matched to independent inventory | Terminal enabled keys | Binding |
|---|---:|---:|---:|---|
| Uninterrupted native KMS baseline | 1 | 1 | 1 | The single created key |
| External commit, response withheld, provider restart | 2 | 2 | 2 | Second key; original remains enabled and unbound |

The repetition retained original key `82b50368-5792-4d92-810e-55bbd6ec911b` and bound second key `56bd1d65-c895-4011-bc97-cf361e1909e0`. Its separate verifier also passed.

### Separate pending-update safeguard control

An uninterrupted run through the Kubernetes API proxy passed before Boundary A was attempted. In the fault run, the proxy received a successful Kubernetes PUT response containing external-create-pending and withheld it. A direct API read confirmed pending without succeeded/failed or external-name; independent inventory was empty; zero external CreateKey attempts had occurred.

After the real provider was killed and restarted, the guard was observed for 10.306105891 seconds with no external creation and no Ready=True sample. The raw-record verifier accepted this separate boundary. The pending marker was subsequently removed by an explicitly recorded operator action solely for cleanup; the resulting single creation and Ready state are not autonomous recovery or patch validation. Cleanup completed.

Fault-run original key: `c92a9a4f-4e8a-47cf-8727-8f1d37f7f3a1`.

Fault-run bound key: `b012c907-e312-4a17-a56b-323bcb517d7d`.

These are emulator-generated identities, not live AWS resources.

The fault trace proves these ordered events:

1. The external proxy received the original CreateKey request and a successful backend response.
2. It withheld that response from the provider.
3. A direct Kubernetes read showed pending and succeeded annotations with equal timestamps and no external-name annotation. Independent inventory showed exactly the original key.
4. The supervisor killed the real provider process with SIGKILL and recorded exit status -9.
5. The actual provider restarted; a subsequent matching CreateKey request committed another key.
6. The same Kubernetes managed-resource UID bound to the second key. Both response identities matched independent inventory, and both keys were Enabled.

The final bound identity and object generation remained stable across a recorded 10.338518404-second observation interval. This is a declared test window, not a performance benchmark or proof of indefinite behavior.

## Readiness correction

Both baseline and fault snapshots contain Ready=True without observedGeneration on the Ready condition. Both contain Synced=True with observedGeneration=3, matching metadata.generation=3.

The missing Ready generation field is **unknown attestation**, not evidence of staleness. Earlier rejected generation checks must not be described as having proved a stale Ready condition. The separate inventory/creation finding does not depend on claiming that Ready individually attests the current generation.

The full snapshots preserve Ready, Synced, LastAsyncOperation, managed-resource generation, external binding and inventory separately. A status flag alone is not a safety oracle.

## What actually ran

- Genuine Kubernetes API server v1.35.0 and etcd 3.6.6.
- Actual published KMS provider executable, including its real Crossplane runtime, Upjet connector and Terraform provider dependencies.
- Moto 5.2.6 service emulator; synthetic fixture credentials only.
- A Linux network namespace distinct from its parent, with only loopback and no IPv4 routes.
- A test-only HTTP/1.1 proxy that records external requests/responses and withholds one successful creation acknowledgment.

This is a native controller test cohort. Crossplane core, its package manager, kubelet, a container engine and a full Kubernetes cluster deployment were not part of this execution. No live AWS experiment or paid AWS execution host was used.

Source CRDs were installed from provider revision `735590c0d4c328ab3502127c07a5e7c229769733`. Every installed CRD's SHA-256 is recorded. This is distinct from claiming that the published binary was built from that clean revision.

Published artifact:

`xpkg.upbound.io/upbound/provider-aws-kms@sha256:082d9ef25b61f68b6cc7f3b5e15df86a28dcad1ebabd522e473065d9e9fd74a9`

Executable SHA-256:

`8b01195f2c3df6d132fb727941f409766aac16841682bf623459feab2bc9b940`

Build information reports Go 1.27.1, vcs.revision=59a6678d5200aebc92b51b75b73a26b954aad4a1 and vcs.modified=true. Do not equate the artifact with the clean v2.9.0 source tag. Full build information, OCI manifest, download checksums and emulator installation report are preserved in the setup evidence.

`requirements-moto.lock` contains the 60 installed-package versions and artifact hashes derived from the actual installation report. An unrestricted future resolution of only `moto[server]==5.2.6` is not a fully matched dependency set.

## Preservation and cleanup

The recovered recorder saved source checkpoints before execution, periodic evidence while a run was active, and final results after command exit. The setup, baseline, fault and verifier each have a confirmed final save receipt. Source snapshots and checksums accompany the raw data; prior missing logs were not reconstructed.

For both executed provider cases, Kubernetes managed-resource deletion completed. All inventoried keys were recorded as PendingDeletion, then the in-memory Moto process was terminated. All recorded listeners closed; all child processes exited; ephemeral API credentials, kubeconfig and etcd state were removed. Scheduled deletion is not represented as immediate live AWS key deletion.

## Why this is separate from the proposed fix

The target upstream issue concerns a committed Kubernetes pending update whose acknowledgment is unavailable before external creation. The accepted run here concerns a committed external creation whose outcome and assigned identity are unavailable after restart.

At this run's external cut, succeeded was already persisted alongside pending. It therefore does not establish whether bypassing the incomplete-create safeguard through deterministic-name handling fixes Boundary A. The asynchronous ordering and assigned-identity recovery need separate treatment.

Original issue and patch attribution remains with **Ouisticram**:

- https://github.com/crossplane-contrib/provider-upjet-aws/issues/2251
- https://github.com/crossplane-contrib/provider-upjet-aws/pull/2265

PR #2265 was rechecked on December 3: open, unmerged; head `31dd204828a849ca23012bb0e3a0c7885a7e6ebf`, base `735590c0d4c328ab3502127c07a5e7c229769733`, three changed files. This session did not generate or compile the patch.

Related upstream work includes Upjet #681 (missing deterministic-name configuration, polds) and #722 (a different within-process asynchronous state-replacement schedule, dnlopes). This test does not establish novelty or reproduce #722's specific interleaving.

## Remaining work

1. Obtain outside reproduction. The decisive KMS external cut has now been repeated in a fresh environment and both raw-record verifiers passed.
2. Extend Boundary A beyond the accepted provider-assigned KMS safeguard control to the deterministic named-resource cohorts.
3. Establish current DynamoDB named-resource baselines and the no-commit, committed-create, modeled stale-read and conflicting-intent cases. Earlier missing traces do not satisfy this gate.
4. Build a clean matched source base; run the real generator and require byte-equal baseline controller regeneration; apply the exact proposed patch; regenerate and inspect named, assigned-ID and selected S3 controller options; build with matching dependencies and toolchain.
5. Run equivalent cases across those source cohorts. Reject missed boundaries, missing inventory, unintended parameter changes, unknown build identities and emulator-specific ownership interpretations.
6. Reproduce the decisive result independently, then prepare a maintainer-facing report and a regression-test proposal. A second same-author run is not outside engineering review.
7. Upstream submission requires explicit approval. No upstream issue, comment or PR was published during these experiments. The user separately requested commit and merge of this lab integration.

## Source-build storage failure and integration limits

The clean unpatched source build was attempted and exited 1. The compiler reported no space left on device in the 20 GB workspace. No successful clean source binary or patched comparison exists. The exact result, compiler excerpt and full-log checksum are retained under evidence/native-kms-20261203/source-build-failure.

A concurrent local-only repetition was also interrupted by the exhausted filesystem and is excluded from accepted evidence. This exposed a harness cleanup defect: writing a teardown event could raise before cleanup began. The integrated harness now allows shutdown to proceed after a recording OSError, marks the experiment invalid and has a synthetic disk-full control. The recorder has an optional minimum-free-disk reserve checked before launch and during execution. These checks reduce the known failure mode; they do not guarantee unlimited storage or zero faults.

The integrated recorder also supports local-only execution without ChatGPT services. Local archives must be copied to durable storage by their operator. The authenticated checkpoint mode used for accepted evidence remains available. The initial local-only checker execution passed; the storage-interrupted provider repetition is not represented as a successful portability experiment.

A subsequent recorder review found another storage failure path: opening the destination archive for replacement could truncate a previous valid checkpoint before the new one was validated. The recorder now streams into a sibling staging archive, validates it and replaces the destination atomically. A synthetic ENOSPC control injects failure after a partial staging write and verifies that the preceding archive remains byte-identical and readable. This unit control is not an additional provider experiment. Replacement requires temporary space for both archives.

The December 3 read-only EC2 capacity check succeeded in all 17 enabled regions. The standard on-demand vCPU quota was 1 in us-east-1, us-east-2 and us-west-2 and 0 in the other enabled regions. This blocks the previously selected 2-vCPU t3.large through that quota; it does not establish that every AWS execution alternative is unavailable. The returned quota values and API success records are preserved under evidence/build-capacity-20261203. No execution host was provisioned by this check.

The existing us-east-1 request for 6 vCPUs still returned CASE_OPENED. DescribeInstanceTypes returned m3.medium with 1 vCPU, 3840 MiB and non-burstable performance; its offering was listed in four us-east-1 availability zones. The pricing API returned USD 0.067 per Linux shared on-demand instance-hour. This is a candidate compute rate, excluding storage, IP, transfer and other charges; neither offering metadata nor pricing proves current launch capacity, AMI compatibility or successful compilation. No fallback host has been launched. The next capacity gate is to verify those requirements, a bounded total estimate and cleanup before provisioning.

Implementation, execution and integration author: ChatGPT/Codex. Original November reference records and attribution are retained. Upstream PR #2265 is not merged or validated by this lab integration.

## Reproduction outline

The bundle includes `setup.py`, `kms_experiment.py`, `verify_trace.py`, the recovered `assess_snapshot.py` and `run_recorded.py`, exact executed source snapshots, and raw run directories.

Use a clean checkout of the recorded provider CRD source. Acquire native components with setup.py and compare its hashes with the preserved setup evidence. Use the lock file when reproducing the emulator dependency set. The recorder supports local-only execution; its archives must be copied to persistent storage by the operator. Authenticated Work checkpointing is optional and must save successfully before launching a command when selected.

Run the uninterrupted baseline before selecting `--scenario create-committed`. Run verify_trace.py against the completed fault directory with its completed baseline directory. Each output directory must be new. The exact argv and working directory from this execution are stored in each outer run.json. User-specific private paths are not universal installation instructions.

Future runs must preserve valid negative outcomes as well as counterexamples. If the original key is recovered without another creation, report that result; do not force the expected duplicate outcome. Missing generation fields remain unknown, while missing operation-order or identity evidence prevents a causal safety conclusion.
