# Enterprise-RBAC-Least-Privilege-Architecture

> **New here? Start with the [step-by-step guide](docs/STEP-BY-STEP.md)** and the **[hands-on walkthrough](docs/WALKTHROUGH.md).** The guide walks through prerequisites, setup, building each component, deploying, verifying, troubleshooting and adapting the project to your own.

Group-based RBAC for our AWS accounts, managed as code. Access is granted to **groups**, never to individual users. Resource-level scoping uses the `Environment` tag and the corporate egress range, and developers are fenced in by a **permission boundary** so they cannot grant themselves more than they were given.

![Architecture](docs/architecture.svg)

## Personas

| Group | Intent | Scope |
|---|---|---|
| `Developers-Group` | Build and operate dev workloads | EC2 read-only everywhere, start/stop/reboot only on `Environment=dev` instances from the corporate IP range |
| `Database-Admins` | Operate RDS | Modify/reboot/snapshot only on `Environment` in `dev`, `stage`; no delete in `prod` |
| `Security-Auditors` | Read-only review | AWS-managed `SecurityAudit` + `ViewOnlyAccess` |
| `Billing-Analysts` | Cost reporting | Cost Explorer, Budgets, CUR read |
| `cloud-engineers` | Platform team | Managed outside this repo (break-glass path: see `PAM-Just-in-Time-Elevation`) |

Full matrix: [docs/permission-matrix.md](docs/permission-matrix.md).

## Repository layout

```
policies/            # customer-managed policy documents (plain JSON, reviewable in PRs)
terraform/           # groups, attachments, boundary, user membership
tests/               # offline policy lint (pytest) + live simulator cases
docs/                # architecture, permission matrix, screenshots
```

## Guard rails

1. **MFA gate** - `SelfService-MFA-Gatekeeper` lets a new user enrol an MFA device and nothing else until `aws:MultiFactorAuthPresent` is true.
2. **Tag conditions** - write actions on EC2/RDS require `aws:ResourceTag/Environment` to match the persona's allowed value.
3. **Source IP** - developer write actions additionally require `aws:SourceIp` in the corporate range (`203.0.113.0/24` is a documentation placeholder; replace in the policy before applying).
4. **Permission boundary** - `dev-boundary` is attached to every developer user. It allows only the services developers legitimately use and explicitly denies IAM privilege-escalation calls and removal of the boundary itself.

## Usage

```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars   # list the users and their groups
terraform init
terraform plan
terraform apply
```

Run the offline checks (no AWS credentials needed):

```bash
pip install -r tests/requirements.txt
pytest -q
```

Run the live simulator cases against an account (read-only calls):

```bash
python tests/simulate.py --account-id 123456789012 --user terso
```

Each case in [`tests/simulation_cases.json`](tests/simulation_cases.json) states the expected decision (`allowed` or `implicitDeny`/`explicitDeny`) for an action, resource and MFA context. A mismatch fails the run.

## Validation evidence

CloudShell output captured while testing the `terso` developer user.

| | |
|---|---|
| ![Group membership and attached policies](docs/screenshots/01-user-groups-and-attached-policies.png) | Group membership and the policies attached to `Developers-Group`, followed by a `simulate-principal-policy` call with `MultiFactorAuthPresent=false`. |
| ![Simulator result with boundary](docs/screenshots/02-simulation-with-permission-boundary.png) | Simulator evaluation after the permission boundary was attached to the user. |
| ![Boundary assignment](docs/screenshots/03-boundary-and-group-policy-attachment.png) | Attaching the boundary and group policy from the CLI. |
| ![Denied action](docs/screenshots/04-simulation-denied-actions.png) | Escalation attempts evaluated as denied. |

## Known limitations

- Tag-based scoping depends on a tagging standard; untagged resources are denied by default, which is intended but surprises people.
- The simulator does not evaluate every condition key (for example `aws:SourceIp` needs `ContextEntries`). Cases that depend on it pass the key explicitly.
- Users are created here for lab accounts. In production, replace `aws_iam_user` with IAM Identity Center permission sets and keep the same policy documents.
