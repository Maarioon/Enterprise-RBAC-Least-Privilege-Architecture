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
