# Architecture

![Architecture](architecture.svg)

## Decisions

**Groups over users.** A user's effective access is the union of their groups. Offboarding is removing group membership, and auditing is `list-group-members`.

**Customer-managed policies in plain JSON.** The documents under `policies/` are the single source of truth and are read by Terraform with `file()`. Reviewers diff JSON, not HCL abstractions.

**Boundary instead of trust.** Developers hold `iam:PassRole`-adjacent permissions only through the boundary. Even if someone later attaches `AdministratorAccess` to a developer user by mistake, the boundary caps the effective permissions.

**Deny-by-default tagging.** Policies allow on tag match only. There is no `Resource: "*"` on a write action.

## Evaluation order (what actually decides a request)

1. Explicit deny anywhere wins (MFA gate, boundary denies).
2. Permission boundary must allow the action.
3. An identity policy (via group) must allow the action.
4. Conditions (`ResourceTag`, `SourceIp`, MFA) are evaluated for each allow.

## Change process

Policy changes go through PR. CI runs the offline policy lint and `terraform validate`. The simulator suite is run manually against the sandbox account before merging anything that widens access.
