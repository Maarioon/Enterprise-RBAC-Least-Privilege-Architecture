output "group_arns" {
  value = { for k, g in aws_iam_group.this : k => g.arn }
}

output "boundary_arn" {
  value = aws_iam_policy.custom["dev-boundary"].arn
}
