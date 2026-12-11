# Full deployment baseline

This is a separate gate from the native controller experiments. It installs
Crossplane core 2.3.3 through Helm and the released AWS family/DynamoDB 2.9.0
packages through Crossplane's package manager. It injects no faults, performs
no live AWS operations and does not validate the current patch.

Requirements: Linux amd64, Docker, Python 3.12+, Helm, kubectl within one minor
of Kubernetes 1.35, internet for component acquisition and at least 32 GiB
free disk. The hosted workflow uses a fresh public-repository standard runner.
Use a disposable machine; Kind creates its Kubernetes node as a container.

From the repository root, use new output/tool directories:

```sh
python3 execution/cluster/baseline.py --tools /tmp/ack-full-tools --output runs/full-cluster-baseline
```

The script pins Kind and its Kubernetes 1.35.8 node image by checksum/digest.
It resolves Crossplane and provider OCI digests before installation, records
the Helm chart archive hash, host tool hashes, Moto base/image identity and
actual runtime pod image IDs. The chart and OS package acquisitions are
recorded; no cryptographic chart signature or permanently locked APT archive
is claimed. Moto uses the retained hash-locked Python dependencies.

The emulator has a ClusterIP service and no host or public service port.
Kubernetes' API must be loopback-bound. Registry/chart acquisition needs
internet; this full-cluster route is not the native network-none route and
does not establish universal runtime egress denial.

Acceptance requires ten seconds of Ready plus current successful
reconciliation, stable managed-resource UID/generation and observed table
incarnation, one independently inventoried intended table and schema, then
provider-driven deletion and empty inventory. These observations do not
prove external ownership. Moto timestamps are weaker identifiers than
service-generated immutable IDs.

Raw command outputs, resource status and inventory are written under the
output directory. Kubeconfig/client keys stay in the separate tools directory
and are removed during cleanup. The script deletes only its `ack-full` Kind
cluster, verifies its containers are absent, and records failures. A final
workflow cleanup step repeats that absence check if an earlier step fails.
Do not run it alongside a preexisting cluster named `ack-full`.

Synthetic acceptance-oracle controls:

```sh
python3 -m unittest discover -s execution/cluster -p 'test_*.py' -v
```

Authoritative setup references:

- https://docs.crossplane.io/v2.3/get-started/install/
- https://docs.crossplane.io/v2.3/packages/providers/
- https://github.com/kubernetes-sigs/kind/releases/tag/v0.33.0
- https://github.com/crossplane/crossplane/blob/v2.3.3/cluster/charts/crossplane/values.yaml
