import os
import boto3
from datetime import datetime

dynamodb = boto3.resource("dynamodb")


def handler(event, context):
    # Tables
    members_table = dynamodb.Table(os.environ["MEMBERS_TABLE"])
    groups_table = dynamodb.Table(os.environ["GROUPS_TABLE"])
    plans_table = dynamodb.Table(os.environ["PLANS_TABLE"])
    benefits_table = dynamodb.Table(os.environ["BENEFITS_TABLE"])
    plan_benefits_table = dynamodb.Table(os.environ["PLAN_BENEFITS_TABLE"])
    group_plans_table = dynamodb.Table(os.environ["GROUP_PLANS_TABLE"])
    member_plans_table = dynamodb.Table(os.environ["MEMBER_PLANS_TABLE"])
    claims_table = dynamodb.Table(os.environ["CLAIMS_TABLE"])

    # ---------- Groups ----------
    groups = [
        {
            "group_code": "GRP-OM-001",
            "group_name": "Omaha Tech Solutions",
            "active": True,
        },
        {
            "group_code": "GRP-OM-002",
            "group_name": "Nebraska Retail Assoc",
            "active": True,
        },
    ]
    for g in groups:
        groups_table.put_item(Item=g)

    # ---------- Plans ----------
    plans = [
        {
            "plan_code": "PPO-BZ-2000",
            "plan_name": "PPO Bronze 2000",
            "plan_type": "PPO",
            "metal_tier": "Bronze",
            "effective_from": "2025-01-01",
            "effective_to": None,
        },
        {
            "plan_code": "HMO-SV-1000",
            "plan_name": "HMO Silver 1000",
            "plan_type": "HMO",
            "metal_tier": "Silver",
            "effective_from": "2025-01-01",
            "effective_to": None,
        },
    ]
    for p in plans:
        plans_table.put_item(Item=p)

    # ---------- Benefits ----------
    benefits = [
        {
            "benefit_code": "OFFICE-VISIT",
            "benefit_name": "Primary Care Office Visit",
            "category": "Medical",
            "description": "Standard PCP office visit",
        },
        {
            "benefit_code": "ER-VISIT",
            "benefit_name": "Emergency Room Visit",
            "category": "Medical",
            "description": "Emergency department services",
        },
        {
            "benefit_code": "PT-VISIT",
            "benefit_name": "Physical Therapy Visit",
            "category": "Medical",
            "description": "Outpatient PT services",
        },
        {
            "benefit_code": "RX-GENERIC",
            "benefit_name": "Generic Prescription Drug",
            "category": "Pharmacy",
            "description": "Tier 1 generic medications",
        },
    ]
    for b in benefits:
        benefits_table.put_item(Item=b)

    # ---------- PlanBenefits (PPO-BZ-2000) ----------
    plan_benefits = [
        {
            "plan_code": "PPO-BZ-2000",
            "benefit_code": "OFFICE-VISIT",
            "coverage_limit": "Unlimited",
            "copay_amount": 25.00,
            "coinsurance_pct": 20.00,
        },
        {
            "plan_code": "PPO-BZ-2000",
            "benefit_code": "ER-VISIT",
            "coverage_limit": "Unlimited",
            "copay_amount": 150.00,
            "coinsurance_pct": 20.00,
        },
        {
            "plan_code": "PPO-BZ-2000",
            "benefit_code": "PT-VISIT",
            "coverage_limit": "30 visits/year",
            "copay_amount": 35.00,
            "coinsurance_pct": 20.00,
        },
        {
            "plan_code": "PPO-BZ-2000",
            "benefit_code": "RX-GENERIC",
            "coverage_limit": "Unlimited",
            "copay_amount": 10.00,
            "coinsurance_pct": 0.00,
        },
    ]
    for pb in plan_benefits:
        plan_benefits_table.put_item(Item=pb)

    # ---------- GroupPlans ----------
    group_plans = [
        {
            "group_code": "GRP-OM-001",
            "plan_code": "PPO-BZ-2000",
            "effective_from": "2025-01-01",
            "effective_to": None,
        }
    ]
    for gp in group_plans:
        group_plans_table.put_item(Item=gp)

    # ---------- Members ----------
    members = [
        {
            "member_number": "M-10001",
            "member_id": 1,
            "first_name": "Alice",
            "last_name": "Johnson",
            "date_of_birth": "1985-03-10",
            "group_code": "GRP-OM-001",
            "active": True,
        },
        {
            "member_number": "M-10002",
            "member_id": 2,
            "first_name": "Bob",
            "last_name": "Singh",
            "date_of_birth": "1978-07-22",
            "group_code": "GRP-OM-001",
            "active": True,
        },
        {
            "member_number": "M-20001",
            "member_id": 3,
            "first_name": "Charlie",
            "last_name": "Nguyen",
            "date_of_birth": "1990-12-05",
            "group_code": "GRP-OM-002",
            "active": True,
        },
    ]
    for m in members:
        members_table.put_item(Item=m)

    # ---------- MemberPlans ----------
    member_plans = [
        {
            "member_number": "M-10001",
            "plan_code": "PPO-BZ-2000",
            "coverage_start": "2025-01-01",
            "coverage_end": None,
            "is_primary": True,
        },
        {
            "member_number": "M-10002",
            "plan_code": "PPO-BZ-2000",
            "coverage_start": "2025-01-01",
            "coverage_end": None,
            "is_primary": True,
        },
    ]
    for mp in member_plans:
        member_plans_table.put_item(Item=mp)

    # ---------- Claims ----------
    now = datetime.utcnow().isoformat() + "Z"
    claims = [
        {
            "claim_number": "CLM-0001",
            "member_number": "M-10001",
            "plan_code": "PPO-BZ-2000",
            "date_of_service": "2025-02-10",
            "date_received": "2025-02-11",
            "claim_amount": 250.00,
            "allowed_amount": 200.00,
            "paid_amount": 150.00,
            "status": "APPROVED",
            "rejection_reason": None,
            "created_at": now,
            "updated_at": now,
        },
        {
            "claim_number": "CLM-0002",
            "member_number": "M-10002",
            "plan_code": "PPO-BZ-2000",
            "date_of_service": "2025-02-15",
            "date_received": "2025-02-16",
            "claim_amount": 1200.00,
            "allowed_amount": 0.00,
            "paid_amount": 0.00,
            "status": "REJECTED",
            "rejection_reason": "Member coverage not active on date of service",
            "created_at": now,
            "updated_at": now,
        },
        {
            "claim_number": "CLM-0003",
            "member_number": "M-10001",
            "plan_code": "PPO-BZ-2000",
            "date_of_service": "2025-03-01",
            "date_received": "2025-03-02",
            "claim_amount": 500.00,
            "allowed_amount": None,
            "paid_amount": None,
            "status": "REVIEW",
            "rejection_reason": None,
            "created_at": now,
            "updated_at": now,
        },
    ]
    for c in claims:
        claims_table.put_item(Item=c)

    return {"statusCode": 200, "body": "Seed data inserted"}
