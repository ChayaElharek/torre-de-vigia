# torre-de-vigia

A personal DevSecOps lab: a hardened Debian server described as code, a containerized API, and a pipeline that blocks vulnerabilities. Security is part of every step from the start, not an add-on at the end.

[Versão em português](README.pt-BR.md)

## Goal

To practice the full cycle in a controlled environment: harden the host, reproduce it with infrastructure as code, run an application in hardened containers, and verify everything automatically on each push. Every relevant decision has its trade-off recorded in this document.

## Architecture

```mermaid
flowchart LR
    C["Client"] -->|"port 8080"| N["Nginx, non-root"]
    subgraph VM["Debian 13 VM: key-only SSH, nftables, fail2ban"]
        N --> A["FastAPI, non-root"]
    end
    GH["GitHub Actions"] -.-> S["gitleaks, ansible-lint, trivy"]
```

Only the proxy is published. The API has no port exposed on the host and is reachable only through the internal Compose network.

## Repository layout

```
.
├── ansible/             # host hardening (roles: ssh, firewall, fail2ban, updates)
├── app/                 # FastAPI app and two-stage Dockerfile
├── proxy/               # Nginx configuration
├── scripts/             # scan-image.sh (Trivy), used locally and in CI
├── compose.yaml
└── .github/workflows/   # security pipeline
```

## Layers and decisions

### Host (Ansible)

| Layer | Configuration | Reason |
|---|---|---|
| SSH | key only; no passwords; no `root` login | removes password brute-force attacks |
| Firewall (nftables) | inbound `drop` policy; only SSH and what is needed | minimal attack surface |
| fail2ban | `sshd` jail reading the systemd journal | extra layer against repeated attempts |
| Updates | `unattended-upgrades` | security fixes applied without intervention |

Decisions and trade-offs:

- **`delete table` instead of `flush ruleset`.** `flush ruleset` wipes every rule on the machine, including the NAT rules Docker creates. Recreating only the firewall table keeps the others intact.
- **Reload the firewall, do not restart it.** On Debian, stopping the service runs a `flush ruleset`. The Ansible handler uses `reload` so container networking is not torn down.
- **Minimal `forward` rules.** Only Docker bridges and DNAT traffic for published ports pass. The trade-off is that containers can reach the internet and talk across different Docker networks.
- **Idempotency.** A second playbook run yields `changed=0`. `ansible-lint` runs on the `production` profile.

### Application

- Non-root container, read-only filesystem, `cap_drop: ALL`, `no-new-privileges`, and a memory limit.
- Two-stage build: dependencies are installed in the first stage, and the final image does not contain `pip`. This removed known vulnerabilities that were bundled inside the installer itself.
- The API is reachable only through the proxy, which runs the `nginx-unprivileged` image.

### Pipeline (GitHub Actions)

| Job | Tool | Checks |
|---|---|---|
| `gitleaks` | Gitleaks | secrets in the commits of each push |
| `ansible-lint` | ansible-lint | best practices in playbooks and roles |
| `image-scan` | Trivy | HIGH and CRITICAL vulnerabilities that have a fix available |

The workflow token is read-only. `image-scan` uses the same `scripts/scan-image.sh` that runs locally, and the job fails when there are findings.

## Verification of the controls

The pipeline controls were tested with intentional failures on a throwaway branch, deleted afterwards and never merged into `main`. Each job failed for the expected reason:

| Job | Failure introduced | Result |
|---|---|---|
| `gitleaks` | A file with a fake key in the format of a cloud access key | Failed: rule `aws-access-token` flagged the file |
| `ansible-lint` | A task without a name and with a `command` that never reports changes | Failed: `name[missing]` and `no-changed-when` |
| `image-scan` | An old, vulnerable version of an HTTP library pinned in the dependencies | Failed: Trivy listed HIGH or CRITICAL vulnerabilities with a fix available |

A pipeline that has never failed has not proven anything, which is why this test exists. The key was fake and no real credential was involved. `gitleaks` scans the commits of each push, so it does not rescan older history on every run.

## Known limitations

- **A single VM:** it does not simulate networking between servers or high availability.
- **No TLS and no API authentication:** proxy traffic is plain text, and any client that can reach it can call the endpoints.
- **`apt-get upgrade` in the Dockerfile is temporary:** it fixes CVEs the base image has not picked up yet, but makes the build less reproducible. It should go away once the base is updated.
- **GitHub Actions pinned by tag**, not by commit hash.
- **Outbound traffic is open in the firewall:** this keeps things simple, but does not stop a compromised process from connecting out.
- **The `docker` group is equivalent to `root` on the host.** Acceptable in a lab, not in production, where rootless Docker or restricted access is used.
- **fail2ban behind NAT:** all connections appear to come from the same IP, so a ban affects every access.
- **The scan finds only known vulnerabilities.** It does not replace code review or application testing.

## How to reproduce

Prerequisite: a Debian 13 VM with SSH, a regular user with `sudo`, and your public key already installed. This bootstrap is manual, because Ansible does not create the first access.

```bash
# 1. Host hardening (disables password login: install your key first)
cd ansible
ansible-playbook hardening.yml --ask-become-pass

# 2. Application
cd ..
docker compose up -d --build
curl -s localhost:8080/health

# 3. Image scan
./scripts/scan-image.sh
```

## Next steps

- TLS on the proxy and request rate limiting.
- Authentication and authorization on the API.
- A second VM on an internal network to study networking and detection.
- Centralized logs and alerting.
- Pin pipeline actions by hash and automate updates with Dependabot.
