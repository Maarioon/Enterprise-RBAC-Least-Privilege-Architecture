# Hands-on walkthrough: build group-based least-privilege RBAC on AWS

This walkthrough takes you from an empty folder to a working RBAC setup: four job-function groups, five customer-managed policies, a permission boundary for developers, an MFA gate, tests that run without AWS, and a simulator that proves the policies behave as intended against a real account. Every step says **what you do**, **why**, and **how to know it worked**.

Allow about 90 minutes. You need an AWS account you can experiment in (a personal lab account, never production), Terraform 1.5+, Python 3.11+ and the AWS CLI.

---

## The mental model (read this first, 3 minutes)

IAM decides every request with a simple order of checks:

1. **Explicit deny wins.** If any applicable policy says `Deny` for the request, it is denied. Nothing can override it.
2. Otherwise the request must be **allowed** by at least one identity policy (group, user or role policy).
3. If the user has a **permission boundary**, the request must *also* be allowed by the boundary. The boundary never grants anything; it is a ceiling.
4. Anything not explicitly allowed is denied (**implicit deny**).

This repository uses all four ideas:

| Idea | Where it lives |
|---|---|
| Grant to groups, not people | `terraform/main.tf` (`aws_iam_group`, `aws_iam_user_group_membership`) |
| Narrow the grant with conditions | `policies/developer-ec2-dev-only.json`, `policies/dba-rds-scoped.json` |
| Hard stop (explicit deny) | `NeverDeleteProd`, `DenyIamPrivilegeEscalation`, `DenyEverythingElseWithoutMFA` |
| Ceiling for developers | `policies/permission-boundary-developer.json`, attached in `aws_iam_user.this` |

---

## Step 1. Get the code and prove the offline tests pass

```powershell
git clone https://github.com/Maarioon/Enterprise-RBAC-Least-Privilege-Architecture.git
cd Enterprise-RBAC-Least-Privilege-Architecture
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r tests/requirements.txt
pytest -q
```

(macOS/Linux: `python3 -m venv .venv && source .venv/bin/activate`.)

**What happens.** `tests/test_policies.py` loads every file in `policies/` and checks, for each one, that it is valid JSON with `"Version": "2012-10-17"`, that no `Allow` statement combines `Action: "*"` with `Resource: "*"`, and that `Sid` values are unique. These are the mistakes that most often slip through code review.

**Success looks like** a line of dots followed by `passed`. No AWS credentials are used.

**Try breaking it on purpose.** Open `policies/billing-analyst.json`, change `"Action": [...]` to `"Action": ["*"]`, run `pytest -q`, and watch `test_no_allow_all_actions_on_all_resources` fail with the file name and `Sid`. Undo the change with `git checkout policies/billing-analyst.json`.

---

## Step 2. Read the policies like an auditor

Open each file in `policies/` and answer the question shown. The answers are given so you can check yourself.

### 2.1 `developer-ec2-dev-only.json` - tags and network as conditions

- Statement `ManageDevInstancesFromCorpNetwork` allows `StartInstances`, `StopInstances` and `RebootInstances` on `arn:aws:ec2:*:*:instance/*` **only if both** conditions are true: the instance has tag `Environment=dev` (`aws:ResourceTag/Environment`) **and** the caller's IP is inside `203.0.113.0/24` (`aws:SourceIp`). Conditions in different blocks are ANDed.
- `203.0.113.0/24` is a documentation-only range (RFC 5737). Replace it with your office or VPN egress range before real use.
- Statement `TagOnCreateOnlyAsDev` lets a developer call `CreateTags` only when the tag they are *writing* (`aws:RequestTag/Environment`) is `dev`. Without this, a developer could re-tag a prod instance as dev and then stop it.

*Question: can a developer stop an untagged instance?* No. The condition needs the tag to exist and equal `dev`; untagged resources fail the condition and are implicitly denied. This is intended.

### 2.2 `dba-rds-scoped.json` - allow narrowly, deny hard

- `DescribeRds` is read-only and unrestricted so DBAs can see everything.
- `OperateNonProdDatabases` allows modify, reboot and snapshot actions only where `aws:ResourceTag/Environment` is `dev` or `stage` (a list inside `StringEquals` means "any of").
- `NeverDeleteProd` is an explicit **Deny** on delete actions where the tag is `prod`. Because deny always wins, even if someone later attaches a broader allow policy to the group, prod databases stay protected.

### 2.3 `selfservice-mfa-gatekeeper.json` - the MFA trap door

This policy is attached to **every** group. Its last statement is the key one:

```json
"Effect": "Deny",
"NotAction": [ "iam:CreateVirtualMFADevice", "iam:EnableMFADevice", ... ],
"Resource": "*",
"Condition": { "BoolIfExists": { "aws:MultiFactorAuthPresent": "false" } }
```

Read it as: *deny everything except the actions needed to enrol an MFA device, whenever the session did not use MFA.* `BoolIfExists` matters: long-term access keys have no MFA key in the request context at all, and `BoolIfExists` treats "key missing" as a match so they are blocked too. The earlier statements use `${aws:username}` so a user can manage only **their own** password, keys and MFA device.

### 2.4 `permission-boundary-developer.json` - the ceiling

- `AllowedServiceCeiling` lists the only services developers may ever use (EC2, S3, logs, CloudWatch, Lambda, DynamoDB, ECR, ECS plus the IAM calls needed for MFA enrolment).
- `DenyIamPrivilegeEscalation` blocks creating users/roles/policies, attaching or putting policies, adding users to groups, editing trust policies and creating access keys. These are exactly the calls an attacker uses to give themselves more power.
- `DenyBoundaryTampering` stops a developer from removing or replacing their own boundary, or deleting or changing the boundary policy's versions.

A boundary does not grant permissions. A developer gets an action only if a **group policy allows it AND the boundary allows it**.

### 2.5 `billing-analyst.json`

Read-only on Cost Explorer (`ce:Get*`, `ce:Describe*`, `ce:List*`), budgets and CUR report definitions. `Resource: "*"` is acceptable here because these APIs do not support resource-level permissions.

---

## Step 3. Understand how Terraform wires it together

Open `terraform/main.tf` and read it top to bottom.

1. `local.custom_policies` maps a policy **name** to a **file**. Terraform creates one `aws_iam_policy.custom` per entry using `file("${local.policy_dir}/${each.value}")`. This is why policies are plain JSON in `policies/`: reviewers see the exact document in pull requests, and the offline tests read the same files.
2. `local.group_policies` is the permission matrix as data. Entries starting `aws:` are AWS-managed policies (for example `SecurityAudit`); entries starting `custom:` refer to the policies above.
3. `local.attachments` flattens that map into one entry per (group, policy) pair, keyed `"Group|policy"`, so `for_each` can create one attachment each. This pattern is worth copying whenever you need a many-to-many relationship in Terraform.
4. `aws_iam_group_policy_attachment.this` picks the ARN: for `custom:` it looks up the policy you just created; for `aws:` it builds the AWS-managed ARN with `trimprefix`.
5. `aws_iam_user.this` creates each user from `var.users`. The line that matters:

   ```hcl
   permissions_boundary = contains(each.value.groups, "Developers-Group") ? aws_iam_policy.custom["dev-boundary"].arn : null
   ```

   Any user in `Developers-Group` is automatically capped by the boundary; nobody can forget it.
6. `aws_iam_user_group_membership.this` places users in groups from `local.memberships`.

---

## Step 4. Describe your own people

```powershell
cd terraform
Copy-Item terraform.tfvars.example terraform.tfvars
notepad terraform.tfvars
```

`terraform.tfvars` maps each user name to a list of groups, for example one user in `Developers-Group` and one in `Billing-Analysts`. Use fictional names in a lab. The file is git-ignored; do not commit real employee lists.

---

## Step 5. Validate, plan, apply

```powershell
terraform init
terraform fmt -check -recursive
terraform validate
terraform plan -out tfplan
```

Read the plan. You should see only `+ create` lines: 5 policies, 4 groups, the group policy attachments, your users, and the group memberships. Then:

```powershell
aws sts get-caller-identity     # confirm this is your LAB account
terraform apply tfplan
```

**Success looks like** `Apply complete!` and `terraform state list` showing `aws_iam_group.this["Developers-Group"]` and friends.

---

## Step 6. Prove the policies do what you think (the simulator)

Reading policies is not proof. IAM has a built-in evaluator, `iam:SimulatePrincipalPolicy`, that applies the real evaluation logic without performing the action. `tests/simulate.py` drives it from a list of cases in `tests/simulation_cases.json`.

A case looks like this:

```json
{ "name": "developer cannot create IAM users",
  "action": "iam:CreateUser",
  "resource": "arn:aws:iam::{account}:user/backdoor",
  "mfa": true,
  "expect": "denied" }
```

Run it for one of your developer users:

```powershell
cd ..
python tests/simulate.py --account-id <YOUR-12-DIGIT-LAB-ACCOUNT-ID> --user <your-developer-user>
```

For each case the script passes `aws:MultiFactorAuthPresent` as a context entry, compares the evaluator's decision with `expect`, and exits non-zero on any mismatch. Cases cover: creating users (denied), attaching AdministratorAccess to oneself (denied), describing instances with MFA (allowed) and without MFA (denied).

> Do not paste your real account ID into screenshots or issues. The repository's own screenshots have it blurred.

---

## Step 7. Make the change you actually need (the loop you will use every day)

1. Write the **case first**: add an entry to `tests/simulation_cases.json` stating what should be allowed or denied.
2. Run the simulator; the new case should fail.
3. Edit the policy JSON (smallest change that works).
4. `pytest -q` (lint) then `terraform plan` (what changes in IAM).
5. `terraform apply`, rerun the simulator, confirm all cases pass.
6. Commit. CI re-runs the offline tests and `terraform validate` on every push.

Example exercise: let `Security-Auditors` read S3 bucket policies. Add a case allowing `s3:GetBucketPolicy`, see it fail, then add the permission to a new policy file, register it in `local.custom_policies`, attach it in `local.group_policies`, apply, and re-run.

---

## Step 8. Roll it back

```powershell
cd terraform
terraform destroy
```

This removes the policies, groups and users it created. Check the IAM console afterwards.

---

## Common mistakes this design avoids (and how to spot them in review)

| Mistake | How it is prevented here |
|---|---|
| Attaching policies directly to users | Only group attachments exist in Terraform |
| `Action: "*"` on `Resource: "*"` | `test_no_allow_all_actions_on_all_resources` fails the build |
| Developer grants themselves admin | Boundary denies IAM write calls and tampering with the boundary |
| Long-term keys bypass MFA | `BoolIfExists` in the gatekeeper deny |
| Untagged resources slipping through | Tag conditions fail closed (implicit deny) |
| Policy changes nobody reviewed | Policies are JSON files in Git; changes go through pull requests |

## Where to go next

- Replace `aws_iam_user` with IAM Identity Center permission sets (keep the same policy JSON).
- Add the break-glass path: see the `PAM-Just-in-Time-Elevation` repository.
- Review access regularly with `Access-Governance-Stale-Credential-Auditor`.
