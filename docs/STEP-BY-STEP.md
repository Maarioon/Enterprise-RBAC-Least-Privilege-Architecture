# Enterprise-RBAC-Least-Privilege-Architecture: step-by-step guide

> Follow this document from top to bottom and you will have the whole project running on your own machine, understand every moving part, and know exactly what to change to build your own version. Commands are given for **Windows PowerShell** and for **macOS / Linux (bash)** wherever they differ.

## Contents

1. [What you are building](#what-you-are-building)
2. [Prerequisites](#prerequisites)
3. [Get the code](#get-the-code)
4. [Project map: what every file is for](#project-map-what-every-file-is-for)
5. [Set up your local environment](#set-up-your-local-environment)
6. [Build and understand it, step by step](#build-and-understand-it-step-by-step)
7. [Deploy the infrastructure](#deploy-the-infrastructure)
8. [Verify it works](#verify-it-works)
9. [How the CI pipeline protects you](#how-the-ci-pipeline-protects-you)
10. [Make it your own](#make-it-your-own)
11. [Troubleshooting](#troubleshooting)
12. [Clean up](#clean-up)
13. [Further reading](#further-reading)

## What you are building

Group-based RBAC for our AWS accounts, managed as code. Access is granted to **groups**, never to individual users. Resource-level scoping uses the `Environment` tag and the corporate egress range, and developers are fenced in by a **permission boundary** so they cannot grant themselves more than they were given.

![Architecture](architecture.svg)

*Figure 1: the architecture you will assemble. The same diagram, with a written walkthrough of every box and arrow, is in [architecture.md](architecture.md).*

| | |
|---|---|
| Difficulty | Intermediate |
| Time to reproduce | 3 to 5 hours including cloud deployment |
| What you need | Git, Python 3.11+, Terraform 1.5+, AWS CLI v2, GNU Make (optional) |
| Cloud cost | Deploying the Terraform creates billable AWS resources; see [Clean up](#clean-up). Running the tests costs nothing. |

**How much has been verified.** The unit tests pass (19 tests on the last run). `terraform validate` passes for the Terraform in this repo, but it has **not** been applied to a real AWS account by the author, so read the plan carefully before you apply. Anything not listed here is a design described in the documentation rather than something measured.

## Prerequisites

Install each tool below, then run its check command. Every check should print a version number rather than an error.

| Tool | Windows (PowerShell) | macOS (Homebrew) | Check |
|---|---|---|---|
| Git | `winget install --id Git.Git -e` | `brew install git` | `git --version` |
| Python 3.12+ | `winget install --id Python.Python.3.12 -e` | `brew install python@3.12` | `python --version` |
| Terraform 1.6.0+ | `winget install --id Hashicorp.Terraform -e` | `brew install hashicorp/tap/terraform` | `terraform version` |
| AWS CLI v2 | `winget install --id Amazon.AWSCLI -e` | `brew install awscli` | `aws --version` |
| GNU Make (optional) | `winget install --id GnuWin32.Make -e` | `xcode-select --install` | `make --version` |

On Linux use your package manager (`apt`, `dnf`, ...) or the vendor's download page for the same tools.

**An AWS account** is also required for the deployment steps. Create one at <https://aws.amazon.com>, then create an IAM user or SSO profile for yourself (do not use the root user for daily work), and configure it:

```bash
aws configure sso        # recommended: short-lived credentials
# or: aws configure         # access key + secret for an IAM user
aws sts get-caller-identity   # prints the account you are about to change
```
Always run that last command before `terraform apply`. It prints the account ID and ARN that Terraform will act on. **Never paste that account ID into a public repository, issue or screenshot.**

## Get the code

```bash
git clone https://github.com/Maarioon/Enterprise-RBAC-Least-Privilege-Architecture.git
cd Enterprise-RBAC-Least-Privilege-Architecture
```
Look around before you run anything:

```bash
ls            # macOS / Linux
dir           # Windows
```
## Project map: what every file is for

| Path | What it is |
|---|---|
| `.editorconfig` | Editor formatting rules |
| `.github/workflows/ci.yml` | GitHub Actions pipeline (lint, test, validate on every push and pull request) |
| `.gitignore` | Files Git must never track (virtualenvs, state, secrets) |
| `LICENSE` | MIT license |
| `Makefile` | Shortcut targets: test, lint, tf-validate |
| `README.md` | Project overview |
| `docs/architecture.md` | Documentation |
| `docs/architecture.svg` | Architecture diagram (vector) |
| `docs/permission-matrix.md` | Documentation |
| `policies/billing-analyst.json` | JSON data or policy document |
| `policies/dba-rds-scoped.json` | JSON data or policy document |
| `policies/developer-ec2-dev-only.json` | JSON data or policy document |
| `policies/permission-boundary-developer.json` | JSON data or policy document |
| `policies/selfservice-mfa-gatekeeper.json` | JSON data or policy document |
| `terraform/.terraform.lock.hcl` | Pinned provider checksums (commit this file) |
| `terraform/main.tf` | Terraform configuration (5 resources) |
| `terraform/outputs.tf` | Terraform configuration (2 outputs) |
| `terraform/terraform.tfvars.example` | Supporting file |
| `terraform/variables.tf` | Terraform configuration (2 variables) |
| `terraform/versions.tf` | Terraform and provider version pins |
| `tests/requirements.txt` | Python dependencies |
| `tests/simulate.py` | Unit tests (0 test functions) |
| `tests/simulation_cases.json` | JSON data or policy document |
| `tests/test_policies.py` | Unit tests (7 test functions) |
| `docs/screenshots/*.png` | 4 screenshots of the working system (account identifiers are blurred) |

## Set up your local environment

**Step 1. Create an isolated Python environment** so this project's packages do not mix with anything else on your machine.

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```
If PowerShell refuses to run the script, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once and retry.

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```
Your prompt now starts with `(.venv)`. Everything you install from here stays inside this folder.

**Step 2. Install the dependencies.**

```bash
pip install pytest
```
**Step 3. Run the tests.** This is the quickest way to prove your environment is correct.

```bash
python -m pytest -v
```
What you should see: every test line ending in `PASSED`, and a final summary like:

```text
19 passed, 1 warning in 0.15s
```
## Build and understand it, step by step

This is the heart of the guide. Each step explains **what** you are building, **why** it is designed that way, and shows the real code from this repository so you can copy the approach for your own project.

### Shortcut commands

The `Makefile` wraps the common commands. Available targets:

```text
test
lint
tf-validate
```
Run one with `make <target>`. On Windows without `make`, open the `Makefile` and run the listed commands by hand.

### Commands and notes from the project documentation

These sections come from the project's own README and cover the project-specific commands in the order the author uses them.

**Usage**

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

## Deploy the infrastructure

> **Read this first.** The commands below create real AWS resources in your account, and some of them cost money while they exist. `terraform plan` is free and changes nothing, so always run it and read it before `apply`. When you finish experimenting run `terraform destroy` (see [Clean up](#clean-up)).

### Terraform root: `terraform`

Files: `main.tf`, `outputs.tf`, `variables.tf`, `versions.tf`. Providers: aws.

**Variables you can set**

| Variable | Type | Default | Meaning |
|---|---|---|---|
| `region` | `string` | `"us-east-1"` | Region for the IAM API endpoint calls (IAM itself is global). |
| `users` | `map(object({` | `{}` | IAM users and the groups they belong to. Users in Developers-Group get the developer permission boundary. |

**Resources it creates and why each exists**

| Resource | Name | Purpose |
|---|---|---|
| `aws_iam_policy` | `custom` | Customer-managed IAM policy |
| `aws_iam_group` | `this` | Supporting resource; see the file |
| `aws_iam_group_policy_attachment` | `this` | Supporting resource; see the file |
| `aws_iam_user` | `this` | Supporting resource; see the file |
| `aws_iam_user_group_membership` | `this` | Supporting resource; see the file |

**Outputs printed after apply:** `group_arns`, `boundary_arn`

**Step 1. Move into the folder and download the providers**

```bash
cd terraform
terraform init
```
`init` downloads the provider plugins and prepares the working directory. It is safe to run repeatedly.

**Step 2. Format and validate** (catches typos and wrong argument names without touching AWS)

```bash
terraform fmt -check
terraform validate
```
You should see `Success! The configuration is valid.`

**Step 3. (Optional) override variables.** Create `terraform.tfvars` next to the `.tf` files. It is git-ignored, so values stay private:

```hcl
region = "us-east-1"
users = {}
```
**Step 4. Preview the changes**

```bash
terraform plan -out tfplan
```
Read the list. `+` means create, `~` update in place, `-` destroy. On a first run you should see only `+` lines. If you see anything you do not understand, stop and ask before continuing.

**Step 5. Apply exactly the plan you reviewed**

```bash
terraform apply tfplan
```
**Step 6. Confirm the result**

```bash
terraform output
terraform state list
```
<details>
<summary><code>terraform/main.tf</code> (79 lines) &mdash; click to read the full file</summary>

```hcl
locals {
  policy_dir = "${path.module}/../policies"

  custom_policies = {
    "developer-ec2-dev-only"     = "developer-ec2-dev-only.json"
    "dba-rds-scoped"             = "dba-rds-scoped.json"
    "billing-analyst"            = "billing-analyst.json"
    "SelfService-MFA-Gatekeeper" = "selfservice-mfa-gatekeeper.json"
    "dev-boundary"               = "permission-boundary-developer.json"
  }

  # "custom:<name>" resolves to a policy in this module, "aws:<name>" to an AWS-managed policy.
  group_policies = {
    "Developers-Group" = [
      "aws:AmazonEC2ReadOnlyAccess",
      "custom:developer-ec2-dev-only",
      "custom:SelfService-MFA-Gatekeeper",
    ]
    "Database-Admins" = [
      "custom:dba-rds-scoped",
      "custom:SelfService-MFA-Gatekeeper",
    ]
    "Security-Auditors" = [
      "aws:SecurityAudit",
      "aws:job-function/ViewOnlyAccess",
      "custom:SelfService-MFA-Gatekeeper",
    ]
    "Billing-Analysts" = [
      "custom:billing-analyst",
      "custom:SelfService-MFA-Gatekeeper",
    ]
  }

  attachments = merge([
    for group, policies in local.group_policies : {
      for p in policies : "${group}|${p}" => { group = group, policy = p }
    }
  ]...)

  memberships = merge([
    for user, cfg in var.users : {
      for g in cfg.groups : "${user}|${g}" => { user = user, group = g }
    }
  ]...)
}

resource "aws_iam_policy" "custom" {
  for_each = local.custom_policies

  name   = each.key
  policy = file("${local.policy_dir}/${each.value}")
}

resource "aws_iam_group" "this" {
  for_each = local.group_policies
  name     = each.key
}

resource "aws_iam_group_policy_attachment" "this" {
  for_each = local.attachments

  group      = aws_iam_group.this[each.value.group].name
  policy_arn = startswith(each.value.policy, "custom:") ? aws_iam_policy.custom[trimprefix(each.value.policy, "custom:")].arn : "arn:aws:iam::aws:policy/${trimprefix(each.value.policy, "aws:")}"
}

resource "aws_iam_user" "this" {
  for_each = var.users

  name = each.key
  # Developers are capped by the boundary regardless of what is attached later.
  permissions_boundary = contains(each.value.groups, "Developers-Group") ? aws_iam_policy.custom["dev-boundary"].arn : null
}

resource "aws_iam_user_group_membership" "this" {
  for_each = local.memberships

  user   = aws_iam_user.this[each.value.user].name
  groups = [aws_iam_group.this[each.value.group].name]
}
```

</details>

<details>
<summary><code>terraform/outputs.tf</code> (7 lines) &mdash; click to read the full file</summary>

```hcl
output "group_arns" {
  value = { for k, g in aws_iam_group.this : k => g.arn }
}

output "boundary_arn" {
  value = aws_iam_policy.custom["dev-boundary"].arn
}
```

</details>

<details>
<summary><code>terraform/variables.tf</code> (22 lines) &mdash; click to read the full file</summary>

```hcl
variable "region" {
  type        = string
  description = "Region for the IAM API endpoint calls (IAM itself is global)."
  default     = "us-east-1"
}

variable "users" {
  type = map(object({
    groups = list(string)
  }))
  description = "IAM users and the groups they belong to. Users in Developers-Group get the developer permission boundary."
  default     = {}

  validation {
    condition = alltrue([
      for u in values(var.users) : alltrue([
        for g in u.groups : contains(["Developers-Group", "Database-Admins", "Security-Auditors", "Billing-Analysts"], g)
      ])
    ])
    error_message = "Unknown group. Allowed: Developers-Group, Database-Admins, Security-Auditors, Billing-Analysts."
  }
}
```

</details>

<details>
<summary><code>terraform/versions.tf</code> (21 lines) &mdash; click to read the full file</summary>

```hcl
terraform {
  required_version = ">= 1.6.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.60"
    }
  }
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      ManagedBy = "terraform"
      Repo      = "Enterprise-RBAC-Least-Privilege-Architecture"
    }
  }
}
```

</details>

## Verify it works

The tests are the executable specification of the behaviour. Run them all, then one file or one test while you work:

```bash
python -m pytest -v
python -m pytest tests/ -k <word-in-test-name> -v
```
| Test file | Test | What it proves |
|---|---|---|
| `tests/test_policies.py` | `test_policy_is_valid_json_with_version` | Policy is valid json with version. |
| `tests/test_policies.py` | `test_no_allow_all_actions_on_all_resources` | No allow all actions on all resources. |
| `tests/test_policies.py` | `test_statement_ids_unique` | Statement ids unique. |
| `tests/test_policies.py` | `test_boundary_blocks_privilege_escalation` | Boundary blocks privilege escalation. |
| `tests/test_policies.py` | `test_developer_write_actions_are_tag_and_ip_scoped` | Developer write actions are tag and ip scoped. |
| `tests/test_policies.py` | `test_mfa_gatekeeper_denies_without_mfa` | Mfa gatekeeper denies without mfa. |
| `tests/test_policies.py` | `test_dba_cannot_delete_prod` | Dba cannot delete prod. |

To see that a test genuinely protects behaviour, break the code on purpose (for example change a threshold constant), run the tests, watch the matching test fail with a clear message, then undo the change.

## How the CI pipeline protects you

`.github/workflows/ci.yml` runs automatically on every push and pull request on GitHub, so nobody can merge code that breaks the checks. Its steps, in order:


Open the **Actions** tab of your fork to watch it run. A red cross means a step failed; click it to read the log, fix the cause locally with the same command, and push again.

<details>
<summary><code>.github/workflows/ci.yml</code> (31 lines) &mdash; click to read the full file</summary>

```yaml
name: ci

on:
  pull_request:
  push:
    branches: [main]

permissions:
  contents: read

jobs:
  policy-lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install -r tests/requirements.txt
      - run: pytest -q

  terraform:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: hashicorp/setup-terraform@v3
        with:
          terraform_version: 1.9.5
      - run: terraform -chdir=terraform fmt -check -recursive
      - run: terraform -chdir=terraform init -backend=false -input=false
      - run: terraform -chdir=terraform validate
```

</details>

## Make it your own

Follow this checklist to turn the project into your own, not a copy of mine:

1. **Fork or copy.** Click *Fork* on GitHub (or `git clone` then delete `.git` and run `git init`) so history starts clean.
2. **Rename identifiers.** Search for the project's resource and package names and replace them with yours: `git grep -n "<old-name>"`.
3. **Set your own values.** Put your region, domain names and sizing in `terraform.tfvars`; nothing account-specific is committed. Never commit state files or credentials.
4. **Change one resource at a time.** Edit a `.tf` file, run `terraform plan`, read the diff, apply, and commit. Small steps are easy to roll back.
5. **Keep the tests green.** They are your safety net when you change thresholds, schemas or rules.
6. **Update the diagram** in `docs/architecture.svg` and the notes in `docs/architecture.md` whenever the design changes, so the documentation stays true.
7. **Never commit secrets or account IDs.** Use environment variables or a secret manager; `.gitignore` already excludes common secret files.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `python` is not recognized | Python not on PATH | Reinstall and tick *Add python.exe to PATH*; or use `py` on Windows |
| `ModuleNotFoundError` when running tests | Virtual environment not active or dependencies not installed | Activate `.venv`, then re-run the install command |
| PowerShell: *running scripts is disabled* | Execution policy | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| `pytest` collects 0 tests | Wrong directory | Run it from the repository root, where `conftest.py` lives |
| `Error: No valid credential sources found` | AWS credentials missing or expired | `aws sso login` or `aws configure`, then `aws sts get-caller-identity` |
| `AccessDenied` during apply | The IAM identity lacks permission | Attach the permissions the failing service needs; the message names the action |
| `BucketAlreadyExists` / name taken | S3 and some other names are global | Add a unique suffix variable to the name |
| `Error acquiring the state lock` | A previous run was interrupted | Confirm nobody else is running, then `terraform force-unlock <ID>` |
| Plan wants to destroy something unexpectedly | Resource renamed or moved | Use `terraform state mv` or a `moved` block instead of recreating |
| Provider download fails (`PROTOCOL_ERROR`, timeout) | Flaky network | Re-run `terraform init`; set `TF_PLUGIN_CACHE_DIR` to cache providers |

## Clean up

Destroy cloud resources as soon as you finish so they stop costing money:

```bash
terraform destroy
```
Review the list, type `yes`, and wait. Afterwards check the AWS console (or `terraform state list`, which should be empty). Some resources such as KMS keys are scheduled for deletion after a waiting period; that is normal.

Leave the Python environment with `deactivate` and delete the `.venv` folder when you no longer need it.

## Further reading

- [Terraform AWS provider docs](https://registry.terraform.io/providers/hashicorp/aws/latest/docs)
- [pytest documentation](https://docs.pytest.org/)
- [AWS documentation](https://docs.aws.amazon.com/)
- [GitHub Actions documentation](https://docs.github.com/actions)

- Architecture write-up for this repo: [architecture.md](architecture.md)

