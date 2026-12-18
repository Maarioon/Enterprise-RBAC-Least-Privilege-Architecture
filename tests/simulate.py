#!/usr/bin/env python3
"""Run IAM Policy Simulator cases against a live principal (read-only API calls).

    python tests/simulate.py --account-id 123456789012 --user terso
"""
import argparse
import json
import pathlib
import sys

import boto3

CASES = pathlib.Path(__file__).with_name("simulation_cases.json")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--account-id", required=True)
    ap.add_argument("--user", required=True)
    ap.add_argument("--source-ip", default="203.0.113.10")
    args = ap.parse_args()

    iam = boto3.client("iam")
    user_arn = f"arn:aws:iam::{args.account_id}:user/{args.user}"
    failures = 0

    for case in json.loads(CASES.read_text()):
        ctx = [
            {"ContextKeyName": "aws:username", "ContextKeyValues": [args.user], "ContextKeyType": "string"},
            {"ContextKeyName": "aws:MultiFactorAuthPresent", "ContextKeyValues": [str(case["mfa"]).lower()], "ContextKeyType": "boolean"},
            {"ContextKeyName": "aws:SourceIp", "ContextKeyValues": [args.source_ip], "ContextKeyType": "ip"},
        ]
        res = iam.simulate_principal_policy(
            PolicySourceArn=user_arn,
            ActionNames=[case["action"]],
            ResourceArns=[case["resource"].format(account=args.account_id, user=args.user)],
            ContextEntries=ctx,
        )["EvaluationResults"][0]
        decision = res["EvalDecision"]
        got = "allowed" if decision == "allowed" else "denied"
        ok = got == case["expect"]
        failures += 0 if ok else 1
        print(f"{'PASS' if ok else 'FAIL'}  {case['name']}  ({decision})")

    print(f"\n{failures} failure(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
