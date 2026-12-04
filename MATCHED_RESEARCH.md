# Matched source-cohort investigation

4 December 2026. Implementation and execution: ChatGPT/Codex.

This extends the accepted KMS evidence in NATIVE_REPORT.md. Prepared code is
distinguished from executed results; this checkpoint does not validate PR #2265.

## Sources and boundaries

- Starting lab main: e9bcf03bdd2a71ad64a29bcdbb518c0156e0083d.
- Clean provider base: 735590c0d4c328ab3502127c07a5e7c229769733.
- Proposed patch: 31dd204828a849ca23012bb0e3a0c7885a7e6ebf, PR #2265,
  authored by Ouisticram. It remains open and has three changed files, without
  generated controllers. The exact fetched diff is retained under
  evidence/source-cohorts-20261204.
- DynamoDB Table uses NameAsIdentifier; KMS Key uses IdentifierFromProvider in
  the base's config/externalname.go. These are source-derived classifications,
  not proofs of ownership or recovery correctness.

Boundary A is a committed Kubernetes pending update with its response withheld
before external creation. Boundary B is a committed external creation with its
response withheld before restart. The harness records them separately.

## Executed emulator prerequisite

The existing emulator-check.sh was inspected. It requires Docker and pins Amazon
DynamoDB Local. Docker is unavailable here. That script was not executed and its
emulator is not silently substituted in any claim about it.

The native cohort instead uses Moto 5.2.6, as in the accepted KMS experiments.
The uninterrupted native DynamoDB API check passed creation, description,
independent inventory, deletion and process/listener cleanup. It ran inside a
new user/network namespace with only loopback and no IPv4 routes. No AWS service
was used. Full records are under evidence/native-dynamodb-20261204.

The first preflight failed before starting Moto: the new checker incorrectly
required a route-file header even when the route file was empty. The corrected
check rejects actual route entries and accepts an empty route file. The failed
run is preserved separately; it is not counted as an emulator execution.

Moto omitted TableId in the measured create/describe metadata. The checker can
corroborate a creation using its name and normalized creation timestamp. This
is weaker than a globally unique service-assigned identity. Timestamp unit
controls reject missing timezone information and check equivalent epoch/offset
representations. Neither timestamps nor fixture intent tags establish ownership.

## Build gate

The earlier ordinary build failed with exhausted storage. The new bounded
attempt uses build_staged.py to compile dependency batches and populate Go's
normal cache before linking the unchanged provider target. It records every
command, exit status, source diff, toolchain environment and module checksums.
It uses the pinned Go 1.27.1 and a read-only module graph. A supervising recorder
enforces a deadline and 2 GiB disk reserve. Changing build order is an experiment
in reducing peak temporary storage, not evidence that compilation succeeded.

The staged attempt was stopped at 07:23:50 UTC (08:23:50 Lagos) when the 2 GiB
reserve was reached during dependency batch 40. The outer recorder reports
exit -15 and unchanged input sources. No provider link occurred. Its verified
final checkpoint is retained under evidence/source-cohorts-20261204/staged-base-01.
The inner build record still said prepared because SIGTERM terminated Python
before its final status write. The builder now handles SIGTERM and records an
interrupted outcome; a real process-signal control with an explicitly synthetic
compiler stub verifies that failure path. This is not a provider experiment.

The later workspace restart restored its initial files and discarded the
disposable compiler cache. Committed code and saved run checkpoints were
recovered; unsaved scratch changes are not claimed as preserved. Repeating the
same build in this storage configuration is not an accepted capacity solution.
No successful clean binary, generated-controller verification or matched
behavioral comparison is claimed. AWS's selected regional standard on-demand quota remains 1 vCPU; its
existing request for 6 vCPUs remains CASE_OPENED. The read-only response is
retained under evidence/build-capacity-20261204. A later temporary-host launch
was rejected; its dedicated metadata resources were subsequently deleted and
absence verified, as recorded below.

The recovered pure-classifier execution passed the exact upstream tests plus
assigned-ID and unknown-type exclusions. Source hashes, test output and the
executed helper are under evidence/source-cohorts-20261204/classifier-01. This
does not prove that generated controllers or the reconciler retain the guard.

The later regional CodeBuild check returned zero concurrent Linux/Small and
Linux/Medium build quotas. Its pricing lookup was partial and is not used as a
complete pricing inventory. EC2 still reports a 1-vCPU standard on-demand quota
and no active instances in us-east-1. An m3.medium candidate fits that vCPU count, but the actual RunInstances call
was rejected with InvalidParameterCombination: the type is not eligible for
Free Tier. The preceding DryRun established permission, not account eligibility.
The account plan readback was FREE/ACTIVE. All ten types returned by the selected
region's free-tier-eligible filter have two default vCPUs. AWS documents that
CPU options do not reduce quota usage, which is based on default vCPUs:
https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/instance-optimize-cpu.html.
No billing-plan change was made.

The attempt created a dedicated IAM role, inline policy, instance profile,
security group and empty private S3 bucket. All were deleted after launch
rejection. Independent readback returned NoSuchEntity for role and profile,
InvalidGroup.NotFound for the group, NoSuchBucket for the bucket, and empty
project instance and volume inventories. No execution host or EBS volume was
created. Shared network configuration was not changed. These statements do not
assert an exact zero bill. Selected API responses, with account and network
parameters omitted, are retained under evidence/build-capacity-20261204.

The local executor temporarily became unavailable with environment_offline.
Repository cleanup continued through GitHub. After the executor recovered,
the final active harness passed all 22 native controls, all 7 reference tests,
byte-identical replay, syntax compilation and whitespace checks. Commands,
exit statuses and raw outputs are retained under
evidence/source-cohorts-20261204/final-cleanup-controls. No provider build was
executed during this cleanup.

## Prepared, not executed

generate_selected.go calls the actual provider configuration and pinned Upjet
controller generator. Its baseline mode requires byte equality for cluster and
namespaced Table, Key and BucketVersioning controllers. Patched output must be
inspected and compiled before any patched behavior is attributed to it. This
selected generation is not a full provider-package regeneration.

dynamodb_experiment.py prepares uninterrupted, pending-acknowledgment, no-commit,
committed-create, modeled stale-observation and conflicting-intent cases. It
uses the real executable, API server and emulator. One modeled stale response
replaces a successful backend DescribeTable response with ResourceNotFound;
both responses are journaled. It is not natural emulator or live AWS consistency.
Fixture intent tags are solely a test device. Conflicting fixture resources
are disposable Moto tables, not shared infrastructure.

verify_dynamodb.py checks raw ordering, component identity, baseline evidence,
operation boundaries, independent inventory and cleanup. A bounded unfavorable
recovery observation can remain a valid trace. Manual pending removal is
recorded solely for cleanup and disqualifies autonomous-recovery claims.

These prepared tools have not yet produced accepted provider results. The
22 native controls pass, including timestamp and termination controls. Their
unit inputs are explicitly synthetic and are not provider experiments. The
DynamoDB verifier now reports readiness, current-generation Synced status and
inventory schema separately; a stable Ready field alone does not establish
autonomous progress.

The recorder's own SIGTERM path now also stops its separate child process
group. A real process control verifies that the child is reaped and the run is
recorded as interrupted. The unexecuted cloud transport adapter was removed
from the active execution directory and preserved on branch
prototype/cloud-build-transport-20261204 at a5c4ce29c05a81c13c3589260bc2165bccd83287.
The historical cloud-handoff-controls manifest still identifies the tested
source state, including that prototype's hash. Its archived outputs are kept
unchanged. The final-cleanup-controls record separately captures the successful
rerun after removing the unused adapter. Cloud transport integration has not
passed validation.

## Open execution gates

1. Obtain sufficient build capacity and finish a clean, pinned base executable.
   The local staged build and EC2 launch both failed; neither is a completed gate.
2. Execute baseline generation with byte equality, generate the proposed patch,
   verify the actual controller options, and compile matched patched and base
   executables with the same dependency set and build flags.
3. Pass uninterrupted DynamoDB reconciliation with each actual executable and
   proxy path before fault experiments. Full Crossplane core/package deployment
   also remains unexecuted; native reconciler tests do not establish that gate.
4. Execute the two persistence boundaries, no-commit, stale-observation and
   conflicting-intent cases. Verify independent inventory, binding, cleanup and
   assigned-ID safeguards. The prepared DynamoDB verifier still needs validation
   against these actual traces, including conflict and cleanup boundaries.
5. Obtain independent reproduction. The preserved same-author KMS repeats do
   not satisfy this requirement.
6. Prepare conclusions and a regression proposal from accepted traces. Any
   upstream submission still requires explicit publication approval.

## Conditions that reject conclusions

- Unknown executable identity or mismatched source/dependency checksums.
- Baseline generation differences that have not been explained and resolved.
- No passing uninterrupted prerequisite for the same cohort and proxy path.
- Missing journals, unmatched request/response records or a missed fault boundary.
- A changed managed-resource UID, missing independent inventory or incomplete cleanup.
- Interpreting a missing Ready observedGeneration as proof of staleness.
- Inferring ownership from a matching name, fixture tag or successful Ready field.
- Attributing dependency, emulator or harness differences to the upstream patch.

Outside reproduction and approval for any upstream submission remain separate
gates. A same-author rerun does not satisfy independent reproduction.
