# Native released-provider experiments

Linux amd64, Python 3.12+, Git, curl and unprivileged user/network namespaces
are required. No Docker, AWS credentials or ChatGPT connection is required for
the local-only route. Component downloads require internet access. Runtime
service traffic is confined to loopback in a fresh network namespace.

These experiments run a genuine Kubernetes API server, etcd, the actual
published KMS controller and Moto. They do not deploy Crossplane core or its
package manager and do not use live AWS. See [NATIVE_REPORT.md](../../NATIVE_REPORT.md)
for accepted findings and limitations.

From the repository root:

```sh
git clone --depth 1 --branch v2.9.0 https://github.com/crossplane-contrib/provider-upjet-aws.git ../provider-upjet-aws
git -C ../provider-upjet-aws rev-parse HEAD
mkdir -p runs
python3 execution/native/setup.py --tools .native-tools --record runs/setup
.native-tools/moto-venv/bin/pip install --require-hashes -r execution/native/requirements-moto.lock
```

The source revision must be 735590c0d4c328ab3502127c07a5e7c229769733. The setup
rejects component and executable checksum differences. The lock file captures
the measured dependency set; unconstrained transitive resolution is not a
matched dependency cohort.

Run the uninterrupted baseline before the external-response experiment:

```sh
python3 execution/native/run_recorded.py --local-only --output runs/kms-baseline --cwd . --input execution/native/kms_experiment.py --input execution/native/assess_snapshot.py --timeout 480 --min-free-gib 2 -- .native-tools/moto-venv/bin/python execution/native/kms_experiment.py --tools .native-tools --source ../provider-upjet-aws --output runs/kms-baseline/experiment --assessor execution/native/assess_snapshot.py --scenario baseline
python3 execution/native/run_recorded.py --local-only --output runs/kms-committed --cwd . --input execution/native/kms_experiment.py --input execution/native/assess_snapshot.py --timeout 480 --min-free-gib 2 -- .native-tools/moto-venv/bin/python execution/native/kms_experiment.py --tools .native-tools --source ../provider-upjet-aws --output runs/kms-committed/experiment --assessor execution/native/assess_snapshot.py --scenario create-committed
python3 execution/native/verify_trace.py runs/kms-committed/experiment --baseline runs/kms-baseline/experiment --output runs/committed-verification.json
```

For the separate Kubernetes pending-update boundary, first establish the
pass-through proxy baseline. Use new run directories:

```sh
python3 execution/native/run_recorded.py --local-only --output runs/kms-proxy-baseline --cwd . --input execution/native/kms_experiment.py --input execution/native/assess_snapshot.py --timeout 480 --min-free-gib 2 -- .native-tools/moto-venv/bin/python execution/native/kms_experiment.py --tools .native-tools --source ../provider-upjet-aws --output runs/kms-proxy-baseline/experiment --assessor execution/native/assess_snapshot.py --scenario api-proxied-baseline
python3 execution/native/run_recorded.py --local-only --output runs/kms-pending --cwd . --input execution/native/kms_experiment.py --input execution/native/assess_snapshot.py --timeout 660 --min-free-gib 2 -- .native-tools/moto-venv/bin/python execution/native/kms_experiment.py --tools .native-tools --source ../provider-upjet-aws --output runs/kms-pending/experiment --assessor execution/native/assess_snapshot.py --scenario pending-ack-lost
python3 execution/native/verify_trace.py runs/kms-pending/experiment --baseline runs/kms-proxy-baseline/experiment --output runs/pending-verification.json
```

Each output directory must be new. Confirm the baseline manifest is valid,
cleanup passed and the recorder completed before proceeding. Read Ready,
generation, binding, inventory and operation counts separately. A valid trace
does not require the expected defect to occur. The pending case removes the
marker only after observing the guard, solely to complete cleanup.

Local-only mode makes checksum-verified archives; it does not automatically
make them durable. Copy them to your own persistent storage. Authenticated
Work checkpointing is optional via --uploader and requires the current trusted
upload helper. Do not put credentials or private API certificates in Git.

Checkpoint archives are staged beside the destination, verified, then atomically
replaced. A failed staging write preserves the preceding valid archive. Allow
disk space for both archives during replacement. This is not a guarantee against
host loss or a substitute for copying local-only archives to durable storage.

Run checker and cleanup controls:

```sh
python3 -m unittest discover -s execution/native -p 'test_*.py' -v
```

These unit tests use explicitly synthetic objects and failure stubs. They are
not additional provider or AWS experiments.
