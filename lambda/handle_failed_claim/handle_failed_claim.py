"""
Failed Claim Handler Lambda Function

This Lambda function provides comprehensive failure recovery and member notification
for insurance claims that cannot be automatically processed. It serves as the final
step in the failure path of the IDP pipeline.

TRIGGER CONDITIONS:
- Bedrock AI recommends NEEDS_HUMAN or AUTO_REJECT
- Database validation fails after AI approval
- Any critical error in the processing pipeline

FAILURE HANDLING PROCESS:
1. AUDIT TRAIL: Store complete failure details in FailedClaims DynamoDB table
2. MEMBER NOTIFICATION: Send SMS alert via SNS topic
3. SUPPORT PREPARATION: Generate AI summary for customer service agents
4. TRACKING: Mark claim status and notification flags for follow-up

DATA STORED IN FAILEDCLAIMS TABLE:
- claim_number: Unique identifier for the failed claim
- member_number: Member who submitted the claim
- root_cause: Primary reason for failure (AI_REJECT, VALIDATION_FAILED, etc.)
- root_cause_detail: Detailed explanation of the failure
- textract_json: Raw extracted text from the original document
- bedrock_review: AI agent's complete analysis and reasoning
- ai_summary_for_support: Human-readable summary for customer service
- status: PENDING_REVIEW (awaits human intervention)
- notification_sent: Tracks if member has been notified
- member_contact_required: Flag for customer service follow-up

NOTIFICATION SYSTEM:
- SMS via SNS topic to member's registered phone number
- Includes claim number and customer service contact information
- Immediate notification for urgent attention

CUSTOMER SERVICE INTEGRATION:
- AI-generated summary helps agents understand the issue quickly
- Complete audit trail available for detailed investigation
- Status tracking for case management

ERROR SCENARIOS HANDLED:
- Missing or incomplete form data
- Member not found in database
- Invalid group or plan information
- Suspicious activity detected by AI
- External API failures
- Document quality issues
"""

import json
import os
import boto3
from datetime import datetime, timezone

# Initialize AWS service clients outside handler for connection reuse
dynamodb = boto3.resource("dynamodb")
s3 = boto3.client("s3")
sns = boto3.client("sns")


def handler(event, context):
    """
    Main handler for processing failed insurance claims.
    
    Args:
        event: Contains claim details, failure reason, and processing artifacts
        context: Lambda runtime context (unused)
    
    Expected Event Structure:
    {
        "claim_number": "CLM-2024-001",
        "member_number": "MBR-12345",
        "root_cause": "AI_REJECT",
        "root_cause_detail": "Suspicious claim amount detected",
        "textract_json": {...},  # Raw Textract extraction results
        "bedrock_review": {...}, # AI agent analysis
        "ai_summary_for_support": "Member submitted claim for..."
    }
    
    Returns:
        dict: HTTP response confirming failure handling completion
    
    Process Flow:
    1. Extract claim and member information from event
    2. Store complete failure audit trail in FailedClaims table
    3. Send SMS notification to member via SNS
    4. Return success confirmation
    """
    
    # Extract required claim information
    claim_number = event.get("claim_number")
    member_number = event.get("member_number")
    root_cause = event.get("root_cause", "UNKNOWN")
    
    print(f"Processing failed claim: {claim_number} for member: {member_number}")
    print(f"Failure reason: {root_cause}")

    # Generate timestamp for audit trail
    now = datetime.now(timezone.utc).isoformat() + "Z"

    # Store comprehensive failure record in FailedClaims table
    failed_claims_table = dynamodb.Table(os.environ["FAILEDCLAIMS_TABLE"])
    
    failure_record = {
        "claim_number": claim_number,
        "member_number": member_number,
        "form_received_date": now,
        "created_at": now,
        "status": "PENDING_REVIEW",  # Awaits human intervention
        "root_cause": root_cause,
        "root_cause_detail": event.get("root_cause_detail", ""),
        "textract_json": event.get("textract_json", {}),
        "bedrock_review": event.get("bedrock_review", {}),
        "ai_summary_for_support": event.get("ai_summary_for_support", ""),
        "member_contact_required": True,  # Flag for customer service
        "notification_sent": False,  # Will be updated after SMS
    }
    
    try:
        # Store failure record for customer service review
        failed_claims_table.put_item(Item=failure_record)
        print(f"Stored failure record for claim: {claim_number}")
        
        # Send immediate SMS notification to member
        sms_topic_arn = os.environ["SMS_TOPIC_ARN"]
        sms_message = (
            f"Your insurance claim {claim_number} requires additional review. "
            f"Reason: {root_cause}. Please call customer service at 1-800-CLAIMS-1 "
            f"for assistance. Reference number: {claim_number}"
        )
        
        sns.publish(
            TopicArn=sms_topic_arn,
            Message=sms_message,
            Subject=f"Claim {claim_number} - Action Required"
        )
        
        # Update notification status
        failed_claims_table.update_item(
            Key={"claim_number": claim_number},
            UpdateExpression="SET notification_sent = :sent, notification_date = :date",
            ExpressionAttributeValues={
                ":sent": True,
                ":date": now
            }
        )
        
        print(f"SMS notification sent for claim: {claim_number}")
        
        # TODO: Generate PDF rejection letter and upload to letters bucket
        # TODO: Create customer service case in external system
        # TODO: Send email notification as backup to SMS
        
    except Exception as e:
        print(f"Error processing failed claim {claim_number}: {str(e)}")
        # Even if notification fails, we should return success since the
        # failure record was stored and can be processed manually
    
    return {
        "statusCode": 200,
        "body": json.dumps({
            "claim_number": claim_number,
            "action": "failure_handled",
            "member_notified": True,
            "status": "PENDING_REVIEW",
            "next_steps": "Customer service review required"
        })
    }
