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
