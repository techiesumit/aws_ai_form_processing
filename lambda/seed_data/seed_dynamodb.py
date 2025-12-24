"""
Database Seed Lambda Function

This Lambda function populates the DynamoDB tables with comprehensive test data
for the insurance claim processing system. It creates a realistic dataset that
demonstrates all aspects of the IDP pipeline including successful and failed scenarios.

PURPOSE:
- Initialize development and testing environments with realistic data
- Provide comprehensive test scenarios for all system components
- Demonstrate relationships between insurance entities
- Support integration testing and demos

DATA MODEL OVERVIEW:
The insurance system uses a normalized relational model implemented in DynamoDB:

1. ORGANIZATIONAL STRUCTURE:
   - Groups: Insurance groups/employers (e.g., "Omaha Tech Solutions")
   - Plans: Insurance plan types (e.g., "PPO Bronze 2000")
   - Benefits: Available benefits (e.g., "Office Visit", "Emergency Room")

2. RELATIONSHIPS:
   - GroupPlans: Which plans are available to each group
   - PlanBenefits: Which benefits are included in each plan (with copays/limits)
   - MemberPlans: Which plans each member is enrolled in

3. MEMBERS AND CLAIMS:
   - Members: Individual policyholders with group affiliations
   - MemberAddress: Address history with effective dates
   - Claims: Processed claims (approved, rejected, under review)
   - FailedClaims: Claims that failed automated processing

SEED DATA SCENARIOS:

SUCCESSFUL PROCESSING:
- Active members with valid group affiliations
- Current plan enrollments with proper effective dates
- Approved claims demonstrating normal processing flow

FAILURE SCENARIOS:
- OCR confidence issues (handwriting unreadable)
- Missing required fields (incomplete forms)
- Member validation failures
- AI rejection examples with detailed reasoning

TEST MEMBERS:
1. Alice Johnson (M-10001):
   - Group: Omaha Tech Solutions
   - Plan: PPO Bronze 2000
   - Status: Active with approved claims
   - Address: Omaha, NE

2. Bob Singh (M-10002):
   - Group: Omaha Tech Solutions  
   - Plan: PPO Bronze 2000
   - Status: Active with mixed claim history
   - Address: Lincoln, NE

3. Charlie Nguyen (M-20001):
   - Group: Nebraska Retail Association
   - Status: Active member
   - Address: Papillion, NE

FAILED CLAIMS EXAMPLES:
1. CLM-9001: Handwriting OCR confidence too low
   - Demonstrates AI reasoning for human review
   - Shows confidence scoring and suggested corrections

2. CLM-9002: Missing required field (Date of Service)
   - Demonstrates automatic rejection for incomplete forms
   - Shows validation rule enforcement

BENEFIT STRUCTURE:
- Office Visits: $25 copay, 20% coinsurance
- Emergency Room: $150 copay, 20% coinsurance  
- Physical Therapy: $35 copay, 30 visits/year limit
- Generic Drugs: $10 copay, no coinsurance

DATA RELATIONSHIPS:
- All members belong to active groups
- All groups have valid plan offerings
- All plans include comprehensive benefit packages
- Claims reference valid members and plans
- Failed claims include complete audit trails

USAGE:
- Run once during environment setup
- Safe to run multiple times (overwrites existing data)
- Provides immediate testing capability
- Supports all IDP pipeline scenarios
"""

import os
import boto3
from datetime import datetime, timezone
import json

# Initialize DynamoDB resource outside handler for connection reuse
dynamodb = boto3.resource("dynamodb")


def handler(event, context):
    """
    Main handler for seeding DynamoDB tables with test data.
    
    Args:
        event: Lambda event (unused)
        context: Lambda runtime context (unused)
    
    Returns:
        dict: HTTP response confirming successful data insertion
    
    Process Flow:
    1. Initialize connections to all DynamoDB tables
    2. Insert organizational data (groups, plans, benefits)
    3. Create relationship mappings (group-plans, plan-benefits)
    4. Add member data with addresses
    5. Insert sample claims (successful and failed)
    6. Return success confirmation
    """
    
    print("Starting database seed operation...")
    
    # Initialize all DynamoDB table connections
    try:
        members_table = dynamodb.Table(os.environ["MEMBERS_TABLE"])
        groups_table = dynamodb.Table(os.environ["GROUPS_TABLE"])
        plans_table = dynamodb.Table(os.environ["PLANS_TABLE"])
        benefits_table = dynamodb.Table(os.environ["BENEFITS_TABLE"])
        plan_benefits_table = dynamodb.Table(os.environ["PLANBENFITS_TABLE"])
        group_plans_table = dynamodb.Table(os.environ["GROUPPLANS_TABLE"])
        member_plans_table = dynamodb.Table(os.environ["MEMBERPLANS_TABLE"])
        claims_table = dynamodb.Table(os.environ["CLAIMS_TABLE"])
        member_address_table = dynamodb.Table(os.environ["MEMBERADDRESS_TABLE"])
        failed_claims_table = dynamodb.Table(os.environ["FAILEDCLAIMS_TABLE"])
        
        print("Successfully connected to all DynamoDB tables")
        
    except KeyError as e:
        print(f"Missing environment variable: {e}")
        return {
            "statusCode": 500,
            "body": json.dumps({"error": f"Missing environment variable: {e}"})
        }

    # Generate current timestamp for audit fields
    now = datetime.now(timezone.utc).isoformat() + "Z"
    
    try:
        # ========== INSURANCE GROUPS ==========
        print("Inserting insurance groups...")
        groups = [
            {
                "group_code": "GRP-OM-001",
                "group_name": "Omaha Tech Solutions",
                "group_type": "EMPLOYER",
                "active": True,
                "contract_start": "2024-01-01",
                "contract_end": "2025-12-31",
                "employee_count": 150,
                "city": "Omaha",
                "state": "NE"
            },
            {
                "group_code": "GRP-OM-002",
                "group_name": "Nebraska Retail Association",
                "group_type": "ASSOCIATION",
                "active": True,
                "contract_start": "2024-01-01",
                "contract_end": "2025-12-31",
                "employee_count": 75,
                "city": "Lincoln",
                "state": "NE"
            },
        ]
        for group in groups:
            groups_table.put_item(Item=group)
        print(f"Inserted {len(groups)} insurance groups")

        # ========== INSURANCE PLANS ==========
        print("Inserting insurance plans...")
        plans = [
            {
                "plan_code": "PPO-BZ-2000",
                "plan_name": "PPO Bronze 2000",
                "plan_type": "PPO",
                "metal_tier": "Bronze",
                "deductible_individual": 2000.00,
                "deductible_family": 4000.00,
                "out_of_pocket_max_individual": 8000.00,
                "out_of_pocket_max_family": 16000.00,
                "effective_from": "2025-01-01",
                "effective_to": None,
                "active": True
            },
            {
                "plan_code": "HMO-SV-1000",
                "plan_name": "HMO Silver 1000",
                "plan_type": "HMO",
                "metal_tier": "Silver",
                "deductible_individual": 1000.00,
                "deductible_family": 2000.00,
                "out_of_pocket_max_individual": 6000.00,
                "out_of_pocket_max_family": 12000.00,
                "effective_from": "2025-01-01",
                "effective_to": None,
                "active": True
            },
        ]
        for plan in plans:
            plans_table.put_item(Item=plan)
        print(f"Inserted {len(plans)} insurance plans")

        # ========== BENEFITS CATALOG ==========
        print("Inserting benefits catalog...")
        benefits = [
            {
                "benefit_code": "OFFICE-VISIT",
                "benefit_name": "Primary Care Office Visit",
                "category": "Medical",
                "subcategory": "Preventive",
                "description": "Standard primary care physician office visit",
                "cpt_codes": ["99213", "99214", "99215"]
            },
            {
                "benefit_code": "ER-VISIT",
                "benefit_name": "Emergency Room Visit",
                "category": "Medical",
                "subcategory": "Emergency",
                "description": "Emergency department services and treatment",
                "cpt_codes": ["99281", "99282", "99283", "99284", "99285"]
            },
            {
                "benefit_code": "PT-VISIT",
                "benefit_name": "Physical Therapy Visit",
                "category": "Medical",
                "subcategory": "Rehabilitation",
                "description": "Outpatient physical therapy services",
                "cpt_codes": ["97110", "97112", "97116"]
            },
            {
                "benefit_code": "RX-GENERIC",
                "benefit_name": "Generic Prescription Drug",
                "category": "Pharmacy",
                "subcategory": "Tier 1",
                "description": "Generic medications (lowest cost tier)",
                "cpt_codes": []
            },
        ]
        for benefit in benefits:
            benefits_table.put_item(Item=benefit)
        print(f"Inserted {len(benefits)} benefit types")

        # ========== PLAN-BENEFIT MAPPINGS ==========
        print("Creating plan-benefit relationships...")
        plan_benefits = [
            # PPO Bronze 2000 Benefits
            {
                "plan_code": "PPO-BZ-2000",
                "benefit_code": "OFFICE-VISIT",
                "coverage_level": "COVERED",
                "coverage_limit": "Unlimited",
                "copay_amount": 25.00,
                "coinsurance_pct": 20.00,
                "deductible_applies": True
            },
            {
                "plan_code": "PPO-BZ-2000",
                "benefit_code": "ER-VISIT",
                "coverage_level": "COVERED",
                "coverage_limit": "Unlimited",
                "copay_amount": 150.00,
                "coinsurance_pct": 20.00,
                "deductible_applies": True
            },
            {
                "plan_code": "PPO-BZ-2000",
                "benefit_code": "PT-VISIT",
                "coverage_level": "COVERED",
                "coverage_limit": "30 visits per calendar year",
                "copay_amount": 35.00,
                "coinsurance_pct": 20.00,
                "deductible_applies": True
            },
            {
                "plan_code": "PPO-BZ-2000",
                "benefit_code": "RX-GENERIC",
                "coverage_level": "COVERED",
                "coverage_limit": "Unlimited",
                "copay_amount": 10.00,
                "coinsurance_pct": 0.00,
                "deductible_applies": False
            },
        ]
        for plan_benefit in plan_benefits:
            plan_benefits_table.put_item(Item=plan_benefit)
        print(f"Created {len(plan_benefits)} plan-benefit relationships")

        # ========== GROUP-PLAN OFFERINGS ==========
        print("Creating group-plan relationships...")
        group_plans = [
            {
                "group_code": "GRP-OM-001",
                "plan_code": "PPO-BZ-2000",
                "effective_from": "2025-01-01",
                "effective_to": None,
                "employer_contribution_pct": 80.0,
                "employee_premium_monthly": 150.00
            },
            {
                "group_code": "GRP-OM-002",
                "plan_code": "HMO-SV-1000",
                "effective_from": "2025-01-01",
                "effective_to": None,
                "employer_contribution_pct": 75.0,
                "employee_premium_monthly": 125.00
            }
        ]
        for group_plan in group_plans:
            group_plans_table.put_item(Item=group_plan)
        print(f"Created {len(group_plans)} group-plan relationships")

        # ========== MEMBERS ==========
        print("Inserting member records...")
        members = [
            {
                "member_number": "M-10001",
                "member_id": 1,
                "first_name": "Alice",
                "last_name": "Johnson",
                "date_of_birth": "1985-03-10",
                "gender": "F",
                "group_code": "GRP-OM-001",
                "enrollment_date": "2024-01-01",
                "active": True,
                "phone_number": "+1-402-555-0101",
                "email": "alice.johnson@omatech.com"
            },
            {
                "member_number": "M-10002",
                "member_id": 2,
                "first_name": "Bob",
                "last_name": "Singh",
                "date_of_birth": "1978-07-22",
                "gender": "M",
                "group_code": "GRP-OM-001",
                "enrollment_date": "2024-01-01",
                "active": True,
                "phone_number": "+1-402-555-0102",
                "email": "bob.singh@omatech.com"
            },
            {
                "member_number": "M-20001",
                "member_id": 3,
                "first_name": "Charlie",
                "last_name": "Nguyen",
                "date_of_birth": "1990-12-05",
                "gender": "M",
                "group_code": "GRP-OM-002",
                "enrollment_date": "2024-06-01",
                "active": True,
                "phone_number": "+1-402-555-0201",
                "email": "charlie.nguyen@neretail.org"
            },
        ]
        for member in members:
            members_table.put_item(Item=member)
        print(f"Inserted {len(members)} member records")

        # ========== MEMBER PLAN ENROLLMENTS ==========
        print("Creating member plan enrollments...")
        member_plans = [
            {
                "member_number": "M-10001",
                "plan_code": "PPO-BZ-2000",
                "coverage_start": "2025-01-01",
                "coverage_end": None,
                "is_primary": True,
                "premium_monthly": 150.00
            },
            {
                "member_number": "M-10002",
                "plan_code": "PPO-BZ-2000",
                "coverage_start": "2025-01-01",
                "coverage_end": None,
                "is_primary": True,
                "premium_monthly": 150.00
            },
        ]
        for member_plan in member_plans:
            member_plans_table.put_item(Item=member_plan)
        print(f"Created {len(member_plans)} member plan enrollments")

        # ========== MEMBER ADDRESSES ==========
        print("Inserting member addresses...")
        member_addresses = [
            {
                "member_number": "M-10001",
                "effective_from": "2024-01-01",
                "street_line_1": "123 Main Street",
                "street_line_2": "Apartment 4B",
                "city": "Omaha",
                "state": "NE",
                "postal_code": "68102",
                "country": "USA",
                "address_type": "HOME",
                "is_current": True,
            },
            {
                "member_number": "M-10002",
                "effective_from": "2023-06-15",
                "street_line_1": "456 Oak Avenue",
                "street_line_2": None,
                "city": "Lincoln",
                "state": "NE",
                "postal_code": "68501",
                "country": "USA",
                "address_type": "HOME",
                "is_current": True,
            },
            {
                "member_number": "M-20001",
                "effective_from": "2025-01-01",
                "street_line_1": "789 Elm Drive",
                "street_line_2": None,
                "city": "Papillion",
                "state": "NE",
                "postal_code": "68046",
                "country": "USA",
                "address_type": "HOME",
                "is_current": True,
            },
        ]
        for address in member_addresses:
            member_address_table.put_item(Item=address)
        print(f"Inserted {len(member_addresses)} member addresses")

        # ========== SAMPLE CLAIMS ==========
        print("Inserting sample claims...")
        claims = [
            {
                "claim_number": "CLM-0001",
                "member_number": "M-10001",
                "plan_code": "PPO-BZ-2000",
                "provider_name": "Dr. Sarah Wilson",
                "provider_npi": "1234567890",
                "date_of_service": "2025-02-10",
                "date_received": "2025-02-11",
                "claim_amount": 250.00,
                "allowed_amount": 200.00,
                "paid_amount": 150.00,
                "member_responsibility": 50.00,
                "diagnosis_code": "Z00.00",
                "procedure_code": "99213",
                "status": "APPROVED",
                "processing_method": "AUTOMATED",
                "created_at": now,
                "updated_at": now,
            },
            {
                "claim_number": "CLM-0002",
                "member_number": "M-10002",
                "plan_code": "PPO-BZ-2000",
                "provider_name": "Emergency Associates",
                "provider_npi": "9876543210",
                "date_of_service": "2025-02-15",
                "date_received": "2025-02-16",
                "claim_amount": 1200.00,
                "allowed_amount": 0.00,
                "paid_amount": 0.00,
                "member_responsibility": 0.00,
                "diagnosis_code": "R50.9",
                "procedure_code": "99283",
                "status": "REJECTED",
                "rejection_reason": "Member coverage not active on date of service",
                "processing_method": "AUTOMATED",
                "created_at": now,
                "updated_at": now,
            },
            {
                "claim_number": "CLM-0003",
                "member_number": "M-10001",
                "plan_code": "PPO-BZ-2000",
                "provider_name": "Midwest Physical Therapy",
                "provider_npi": "5555555555",
                "date_of_service": "2025-03-01",
                "date_received": "2025-03-02",
                "claim_amount": 500.00,
                "allowed_amount": None,
                "paid_amount": None,
                "member_responsibility": None,
                "diagnosis_code": "M25.561",
                "procedure_code": "97110",
                "status": "UNDER_REVIEW",
                "processing_method": "MANUAL",
                "created_at": now,
                "updated_at": now,
            },
        ]
        for claim in claims:
            claims_table.put_item(Item=claim)
        print(f"Inserted {len(claims)} sample claims")

        # ========== FAILED CLAIMS (IDP SCENARIOS) ==========
        print("Inserting failed claims for IDP testing...")
        failed_claims = [
            {
                "claim_number": "CLM-9001",
                "member_number": "M-10001",
                "form_received_date": "2025-03-15T14:30:00Z",
                "created_at": now,
                "status": "PENDING_REVIEW",
                "root_cause": "OCR_CONFIDENCE_LOW",
                "root_cause_detail": "Member ID field confidence 62%, below 90% threshold",
                "textract_json": {
                    "member_number": {
                        "value": "M-1000l",  # OCR confusion: 1 vs l
                        "confidence": 62.3,
                        "textType": "HANDWRITING",
                        "boundingBox": {"top": 0.15, "left": 0.25, "width": 0.12, "height": 0.03}
                    },
                    "claim_amount": {
                        "value": "150.00",
                        "confidence": 98.7,
                        "textType": "PRINTED"
                    }
                },
                "bedrock_review": {
                    "model_used": "claude-3-sonnet",
                    "analysis_timestamp": now,
                    "flags": ["member_number_low_confidence", "handwriting_quality_poor"],
                    "suggested_corrections": {"member_number": "M-10001"},
                    "recommendation": "NEEDS_HUMAN",
                    "confidence_score": 78.5,
                    "reasoning": "OCR extracted 'M-1000l' with low confidence (62%). Database lookup suggests valid member M-10001 exists. Likely OCR error confusing digit '1' with lowercase 'l'. Human verification recommended before processing."
                },
                "ai_summary_for_support": "Claim CLM-9001 from Alice Johnson: Handwritten member ID unclear due to poor handwriting quality. OCR confidence only 62%. Likely member M-10001 based on database match. Requires manual verification of member ID before processing $150 claim.",
                "member_contact_required": True,
                "notification_sent": False,
                "priority": "MEDIUM",
                "estimated_resolution_time": "24 hours"
            },
            {
                "claim_number": "CLM-9002",
                "member_number": "M-10002",
                "form_received_date": "2025-03-16T09:15:00Z",
                "created_at": now,
                "status": "PENDING_REVIEW",
                "root_cause": "MISSING_REQUIRED_FIELD",
                "root_cause_detail": "Date of Service field is blank or unreadable",
                "textract_json": {
                    "member_number": {
                        "value": "M-10002",
                        "confidence": 98.1,
                        "textType": "PRINTED"
                    },
                    "date_of_service": {
                        "value": "",
                        "confidence": 0,
                        "textType": "UNKNOWN",
                        "note": "Field appears blank"
                    },
                    "claim_amount": {
                        "value": "75.50",
                        "confidence": 96.8,
                        "textType": "PRINTED"
                    }
                },
                "bedrock_review": {
                    "model_used": "claude-3-sonnet",
                    "analysis_timestamp": now,
                    "flags": ["missing_required_field", "incomplete_form"],
                    "suggested_corrections": None,
                    "recommendation": "AUTO_REJECT",
                    "confidence_score": 99.2,
                    "reasoning": "Form is incomplete. Date of Service is a mandatory field for claim processing but appears blank. Cannot determine service eligibility without this information. Form must be resubmitted with complete information."
                },
                "ai_summary_for_support": "Claim CLM-9002 from Bob Singh: Form incomplete - missing Date of Service (required field). Member ID and claim amount ($75.50) are clear, but cannot process without service date. Member needs to resubmit complete form.",
                "member_contact_required": True,
                "notification_sent": False,
                "priority": "LOW",
                "estimated_resolution_time": "Member resubmission required"
            },
        ]
        for failed_claim in failed_claims:
            failed_claims_table.put_item(Item=failed_claim)
        print(f"Inserted {len(failed_claims)} failed claims for testing")

        print("Database seed operation completed successfully!")
        
        # Summary of inserted data
        summary = {
            "groups": len(groups),
            "plans": len(plans),
            "benefits": len(benefits),
            "plan_benefits": len(plan_benefits),
            "group_plans": len(group_plans),
            "members": len(members),
            "member_plans": len(member_plans),
            "member_addresses": len(member_addresses),
            "claims": len(claims),
            "failed_claims": len(failed_claims)
        }
        
        return {
            "statusCode": 200,
            "body": json.dumps({
                "message": "Database seed operation completed successfully",
                "timestamp": now,
                "records_inserted": summary,
                "total_records": sum(summary.values())
            })
        }
        
    except Exception as e:
        print(f"Error during seed operation: {str(e)}")
        return {
            "statusCode": 500,
            "body": json.dumps({
                "error": "Database seed operation failed",
                "details": str(e),
                "timestamp": now
            })
        }
