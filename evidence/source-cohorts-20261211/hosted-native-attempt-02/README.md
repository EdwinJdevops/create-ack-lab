# Hosted native attempt 02

Run: https://github.com/EdwinJdevops/create-ack-lab/actions/runs/48780464790
Job: 149967236432. Lab source: e3b616e7c399be824eddb59e32aee9df5c499f8c.

`job.log` contains the connector-returned UTF-8 job log with a final newline.
`decoded` contains selected records extracted by removing the outer job-log
timestamp prefix and normalizing trailing whitespace. Those files are not
original archive bytes. The complete log retains setup, provider and failure
details not duplicated in the decoded subset.

Accepted: baseline and API-proxied baseline. Rejected: pending-ack-lost,
because proxy TLS failures lacked adequate attribution. Remaining scenarios
were not run. No live AWS, patch comparison, full Crossplane deployment or
independent operator reproduction occurred in this run.
