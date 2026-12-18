"""Offline policy lint. Runs in CI without AWS credentials."""
import json
import pathlib

import pytest

POLICY_DIR = pathlib.Path(__file__).resolve().parent.parent / "policies"
POLICIES = sorted(POLICY_DIR.glob("*.json"))


def _statements(doc):
    stmts = doc["Statement"]
    return stmts if isinstance(stmts, list) else [stmts]


def _as_list(v):
    return v if isinstance(v, list) else [v]


@pytest.mark.parametrize("path", POLICIES, ids=lambda p: p.name)
def test_policy_is_valid_json_with_version(path):
    doc = json.loads(path.read_text())
    assert doc["Version"] == "2012-10-17"
    assert _statements(doc)


@pytest.mark.parametrize("path", POLICIES, ids=lambda p: p.name)
def test_no_allow_all_actions_on_all_resources(path):
    for s in _statements(json.loads(path.read_text())):
        if s["Effect"] != "Allow":
            continue
        actions = _as_list(s.get("Action", []))
        assert not ("*" in actions and s.get("Resource") == "*"), f"{path.name}:{s.get('Sid')}"


@pytest.mark.parametrize("path", POLICIES, ids=lambda p: p.name)
def test_statement_ids_unique(path):
    sids = [s["Sid"] for s in _statements(json.loads(path.read_text())) if "Sid" in s]
    assert len(sids) == len(set(sids))


def test_boundary_blocks_privilege_escalation():
    doc = json.loads((POLICY_DIR / "permission-boundary-developer.json").read_text())
    denied = set()
    for s in _statements(doc):
        if s["Effect"] == "Deny":
            denied.update(_as_list(s["Action"]))
    for required in [
        "iam:CreateUser",
        "iam:AttachUserPolicy",
        "iam:PutUserPolicy",
        "iam:CreatePolicyVersion",
        "iam:DeleteUserPermissionsBoundary",
        "iam:PutUserPermissionsBoundary",
    ]:
        assert required in denied, f"boundary must deny {required}"


def test_developer_write_actions_are_tag_and_ip_scoped():
    doc = json.loads((POLICY_DIR / "developer-ec2-dev-only.json").read_text())
    stmt = next(s for s in _statements(doc) if s["Sid"] == "ManageDevInstancesFromCorpNetwork")
    cond = stmt["Condition"]
    assert cond["StringEquals"]["aws:ResourceTag/Environment"] == "dev"
    assert "aws:SourceIp" in cond["IpAddress"]


def test_mfa_gatekeeper_denies_without_mfa():
    doc = json.loads((POLICY_DIR / "selfservice-mfa-gatekeeper.json").read_text())
    deny = next(s for s in _statements(doc) if s["Effect"] == "Deny")
    assert deny["Condition"]["BoolIfExists"]["aws:MultiFactorAuthPresent"] == "false"
    assert "NotAction" in deny


def test_dba_cannot_delete_prod():
    doc = json.loads((POLICY_DIR / "dba-rds-scoped.json").read_text())
    deny = next(s for s in _statements(doc) if s["Effect"] == "Deny")
    assert "rds:DeleteDBInstance" in deny["Action"]
    assert deny["Condition"]["StringEquals"]["aws:ResourceTag/Environment"] == "prod"
