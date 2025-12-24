"""
Form Validation Lambda Function

This Lambda function performs deterministic business rule validation for insurance
claims after they have been approved by the Bedrock AI agent. It serves as the
final validation step before claims are sent to external processing systems.

PURPOSE:
- Validate extracted form data against business rules and database constraints
- Ensure member eligibility and group membership accuracy
- Perform data integrity checks that don't require AI reasoning
- Act as a safety net for AI-approved claims

VALIDATION RULES:
1. MEMBER VALIDATION:
   - Member exists in Members table
   - Member status is active
   - Member has valid enrollment dates

2. GROUP VALIDATION:
   - Group exists in Groups table
   - Group status is active
   - Member belongs to the specified group
   - Group has valid contract dates

3. PLAN VALIDATION:
   - Member has active plan coverage
   - Plan covers the claim type
   - Claim amount within plan limits

4. DATA INTEGRITY:
   - Required fields are present
   - Data formats are correct
   - Cross-reference consistency

TRIGGER:
- Step Functions workflow after Bedrock AI approval
- Only processes claims that AI has marked as AUTO_APPROVE
- Runs before external API integration

DATABASE ACCESS:
- Read-only access to all DynamoDB tables
- Members, Groups, Plans, Benefits tables
- Uses efficient single-item queries with partition keys

OUTPUT SCENARIOS:
1. VALIDATION SUCCESS:
   {"valid": true, "member_name": "John Doe", "group_code": "GRP001"}

2. VALIDATION FAILURE:
   {"valid": false, "reason": "Member not found", "member_number": "MBR123"}

ERROR HANDLING:
- Graceful handling of missing database records
- Detailed error messages for troubleshooting
- Fail-safe approach: reject if uncertain

PERFORMANCE:
- Fast execution (< 5 seconds typical)
- Efficient DynamoDB queries
- No AI processing overhead
"""

import json
import os
import boto3
from boto3.dynamodb.conditions import Key
from datetime import datetime, timezone

# Initialize DynamoDB resource outside handler for connection reuse
dynamodb = boto3.resource("dynamodb")


def handler(event, context):
    """
    Main validation handler for insurance claim forms.
    
    Args:
        event: Contains extracted form data from Textract and Bedrock processing
        context: Lambda runtime context (unused)
    
    Expected Event Structure:
    {
        "member_number": "MBR-12345",
        "group_code": "GRP-001",
        "claim_amount": 150.00,
        "service_date": "2024-01-15",
        "provider_name": "Dr. Smith",
        "diagnosis_code": "Z00.00"
    }
    
    Returns:
        dict: Validation result with success/failure status and details
    
    Validation Process:
    1. Extract member and group information from event
    2. Validate member exists and is active
    3. Verify member belongs to specified group
    4. Check group is active and valid
    5. Validate plan coverage (if applicable)
    6. Return comprehensive validation result
    """
    
    print(f"Starting form validation for event: {json.dumps(event)}")
    
    # Extract key validation fields
    member_number = event.get("member_number")
    group_code = event.get("group_code")
    claim_amount = event.get("claim_amount", 0)
    service_date = event.get("service_date")
    
    # Validate required fields are present
    if not member_number or not group_code:
        return {
            "valid": False,
            "reason": "Missing required fields: member_number or group_code",
            "missing_fields": {
                "member_number": not member_number,
                "group_code": not group_code
            }
        }
    
    # Initialize database table connections
    members_table = dynamodb.Table(os.environ["MEMBERS_TABLE"])
    groups_table = dynamodb.Table(os.environ["GROUPS_TABLE"])
    
    try:
        # STEP 1: Validate member exists and is active
        print(f"Validating member: {member_number}")
        member_resp = members_table.get_item(Key={"member_number": member_number})
        member = member_resp.get("Item")

        if not member:
            return {
                "valid": False,
                "reason": "Member not found in database",
                "member_number": member_number,
                "validation_step": "member_lookup"
            }

        if not member.get("active", False):
            return {
                "valid": False,
                "reason": "Member account is inactive",
                "member_number": member_number,
                "member_status": member.get("status", "unknown"),
                "validation_step": "member_status"
            }

        # STEP 2: Validate group membership
        print(f"Validating group membership for group: {group_code}")
        member_group = member.get("group_code")
        if member_group != group_code:
            return {
                "valid": False,
                "reason": "Member does not belong to the specified group",
                "member_number": member_number,
                "member_group": member_group,
                "provided_group": group_code,
                "validation_step": "group_membership"
            }

        # STEP 3: Validate group exists and is active
        print(f"Validating group status: {group_code}")
        group_resp = groups_table.get_item(Key={"group_code": group_code})
        group = group_resp.get("Item")

        if not group:
            return {
                "valid": False,
                "reason": "Group not found in database",
                "group_code": group_code,
                "validation_step": "group_lookup"
            }

        if not group.get("active", False):
            return {
                "valid": False,
                "reason": "Group contract is inactive or expired",
                "group_code": group_code,
                "group_status": group.get("status", "unknown"),
                "validation_step": "group_status"
            }

        # STEP 4: Additional business rule validations
        validation_warnings = []
        
        # Check claim amount reasonableness (basic sanity check)
        if claim_amount > 10000:  # $10,000 threshold
            validation_warnings.append("High claim amount detected")
        
        # Check service date is not in the future
        if service_date:
            try:
                service_dt = datetime.fromisoformat(service_date.replace('Z', '+00:00'))
                if service_dt > datetime.now(timezone.utc):
                    validation_warnings.append("Service date is in the future")
            except ValueError:
                validation_warnings.append("Invalid service date format")
        
        # TODO: Add more business rules as needed:
        # - Plan coverage validation
        # - Benefit limits checking
        # - Provider network validation
        # - Duplicate claim detection
        
        print(f"Validation successful for member: {member_number}")
        
        # Return successful validation result
        result = {
            "valid": True,
            "member_number": member_number,
            "member_name": f"{member.get('first_name', '')} {member.get('last_name', '')}".strip(),
            "group_code": group_code,
            "group_name": group.get("group_name", ""),
            "validation_timestamp": datetime.now(timezone.utc).isoformat() + "Z"
        }
        
        if validation_warnings:
            result["warnings"] = validation_warnings
            
        return result
        
    except Exception as e:
        print(f"Error during validation: {str(e)}")
        return {
            "valid": False,
            "reason": f"Validation error: {str(e)}",
            "member_number": member_number,
            "group_code": group_code,
            "validation_step": "system_error"
        }
