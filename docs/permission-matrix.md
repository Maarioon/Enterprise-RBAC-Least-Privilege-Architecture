# Permission matrix

`A` allowed, `T` allowed only with matching tag, `M` requires MFA, `-` denied (implicit).

| Capability | Developers | Database-Admins | Security-Auditors | Billing-Analysts |
|---|---|---|---|---|
| Describe EC2 / VPC | A | A | A | - |
| Start/Stop/Reboot EC2 | T (`dev`) + corp IP | - | - | - |
| Terminate EC2 | - | - | - | - |
| Describe RDS | A | A | A | - |
| Modify / Reboot / Snapshot RDS | - | T (`dev`,`stage`) | - | - |
| Delete RDS | - | - (deny in `prod`) | - | - |
| Read CloudTrail / Config / IAM metadata | - | - | A | - |
| Cost Explorer / Budgets | - | - | - | A |
| Create IAM users / roles / policies | - (boundary deny) | - | - | - |
| Attach or detach a permission boundary | - (boundary deny) | - | - | - |
| Manage own MFA device | A | A | A | A |
| Anything else before MFA is present | - (gatekeeper deny) | - | - | - |

MFA is enforced by `SelfService-MFA-Gatekeeper`, which is attached to every group.
