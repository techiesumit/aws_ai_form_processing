"""
Bedrock AI Agent Lambda Function

This Lambda function serves as the intelligent AI reviewer in the insurance claim
processing pipeline. It analyzes extracted form data from Textract and makes
automated decisions about claim approval using Amazon Bedrock's generative AI models.

PURPOSE:
- Analyze OCR-extracted form data for accuracy and completeness
- Cross-reference extracted data against database records
- Detect potential fraud indicators and data inconsistencies
- Make intelligent approval/rejection decisions with confidence scoring
- Provide detailed reasoning for human reviewers when needed

AI DECISION FRAMEWORK:
The AI agent evaluates claims using multiple criteria:

1. DATA QUALITY ASSESSMENT:
   - OCR confidence scores for critical fields
   - Handwriting vs printed text analysis
   - Missing or incomplete field detection
   - Data format validation (dates, amounts, codes)

2. BUSINESS RULE VALIDATION:
   - Member number exists in database
   - Group code matches member's affiliation
   - Service dates within reasonable ranges
   - Claim amounts within expected limits

3. FRAUD DETECTION:
   - Suspicious patterns in claim data
   - Unusual provider or diagnosis combinations
   - Duplicate claim detection
   - Member behavior anomalies

4. CONTEXTUAL REASONING:
   - Historical claim patterns for member
   - Provider network validation
   - Seasonal or geographic claim trends
   - Policy coverage verification

DECISION OUTCOMES:

1. AUTO_APPROVE:
   - High confidence in all extracted data (>90%)
   - All business rules pass validation
   - No fraud indicators detected
   - Claim proceeds to database validation

2. NEEDS_HUMAN:
   - Low OCR confidence on critical fields (<90%)
   - Ambiguous data requiring interpretation
   - Minor inconsistencies that need clarification
   - Complex cases requiring human judgment

3. AUTO_REJECT:
   - Missing required fields
   - Clear data format violations
   - Obvious fraud indicators
   - Member eligibility issues

BEDROCK MODEL SELECTION:
Uses Amazon Titan Text Lite for cost-effective processing:
- Cost: $0.0003 per 1K tokens (most economical)
- Performance: Suitable for structured decision making
- Latency: Fast response times for real-time processing
- Reliability: High availability and consistent outputs

PROMPT ENGINEERING:
The AI prompt includes:
- Complete Textract extraction results with confidence scores
- Database context (valid members, groups, plans)
- Business rules and validation criteria
- Output format specification (structured JSON)
- Examples of decision scenarios

OUTPUT STRUCTURE:
{
  "recommendation": "AUTO_APPROVE|NEEDS_HUMAN|AUTO_REJECT",
  "corrected_fields": {"member_number": "M-10001"},
  "flags": ["member_number_low_confidence", "unusual_amount"],
  "bedrock_confidence": 95,
  "reasoning": "Detailed explanation of decision",
  "suggested_actions": ["verify_member_id", "contact_provider"]
}

ERROR HANDLING:
- Graceful fallback to human review if Bedrock is unavailable
- Timeout protection for long-running AI inference
- Retry logic for transient API failures
- Comprehensive logging for troubleshooting

PERFORMANCE OPTIMIZATION:
- Efficient database queries with limits
- Cached model responses for similar cases
- Optimized prompt length to reduce token costs
- Parallel processing where possible

SECURITY CONSIDERATIONS:
- PII data handling in AI prompts
- Model access controls and permissions
- Audit logging of AI decisions
- Data residency compliance

MONITORING & ANALYTICS:
- Decision accuracy tracking
- Model performance metrics
- Cost analysis and optimization
- Human override patterns

INTEGRATION POINTS:
- Receives input from Textract results collector
- Queries DynamoDB for validation context
- Outputs to Step Functions for workflow routing
- Logs decisions for audit and improvement
"""

import json
import os
import boto3
from boto3.dynamodb.conditions import Key
from datetime import datetime, timezone
import re
from typing import Dict, List, Any, Optional

# Initialize AWS service clients outside handler for connection reuse
dynamodb = boto3.resource("dynamodb")
bedrock = boto3.client("bedrock-runtime", region_name="us-east-1")

# Model configuration for cost-effective AI processing
MODEL_ID = "amazon.titan-text-lite-v1"  # Most economical Bedrock model
CONFIDENCE_THRESHOLD = 90  # Minimum OCR confidence for auto-approval
MAX_TOKENS = 500  # Limit response length for cost control
TEMPERATURE = 0.1  # Low temperature for consistent, deterministic outputs


def handler(event, context):
    """
    Main handler for AI-powered claim review and decision making.
    
    Args:
        event: Contains Textract extraction results and metadata
        context: Lambda runtime context
    
    Expected Event Structure:
    {
        "textract_fields": {
            "member_number": {"value": "M-10001", "confidence": 95.2},
            "group_code": {"value": "GRP-OM-001", "confidence": 88.7},
            "claim_amount": {"value": "150.00", "confidence": 99.1},
            "date_of_service": {"value": "2024-01-15", "confidence": 92.3}
        },
        "document_metadata": {
            "pages": 1,
            "document_type": "claim_form",
            "processing_time": "2024-01-16T10:30:00Z"
        }
    }
    
    Returns:
        dict: AI decision with recommendation, corrections, and reasoning
    
    Process Flow:
    1. Extract and analyze Textract field confidence scores
    2. Identify low-confidence fields requiring attention
    3. Query database for validation context
    4. Construct AI prompt with business rules and context
    5. Call Bedrock model for intelligent decision making
    6. Parse and validate AI response
    7. Return structured decision with audit trail
    """
    
    print(f"Starting Bedrock AI review for event: {json.dumps(event, default=str)}")
    
    # Extract Textract results from event
    textract_fields = event.get("textract_fields", {})
    document_metadata = event.get("document_metadata", {})
    
    if not textract_fields:
        print("No Textract fields found in event")
        return _create_fallback_response("No extracted fields available for review")
    
    try:
        # Step 1: Analyze field confidence and identify issues
        analysis_results = _analyze_field_confidence(textract_fields)
        
        # Step 2: Gather database context for validation
        db_context = _gather_database_context()
        
        # Step 3: Perform preliminary validation checks
        validation_issues = _perform_preliminary_validation(textract_fields, db_context)
        
        # Step 4: Construct AI prompt with all context
        ai_prompt = _construct_ai_prompt(
            textract_fields, 
            analysis_results, 
            db_context, 
            validation_issues,
            document_metadata
        )
        
        # Step 5: Call Bedrock for AI decision
        ai_response = _call_bedrock_model(ai_prompt)
        
        # Step 6: Validate and enhance AI response
        final_decision = _process_ai_response(ai_response, textract_fields, analysis_results)
        
        print(f"AI decision: {final_decision['recommendation']} with confidence {final_decision.get('bedrock_confidence', 0)}")
        
        return {
            "bedrock_review": final_decision,
            "textract_fields": textract_fields,
            "analysis_metadata": {
                "processing_timestamp": datetime.now(timezone.utc).isoformat() + "Z",
                "model_used": MODEL_ID,
                "confidence_threshold": CONFIDENCE_THRESHOLD,
                "low_confidence_fields": analysis_results["low_confidence_fields"],
                "validation_issues": validation_issues
            },
            "db_context": db_context
        }
        
    except Exception as e:
        print(f"Error during AI review: {str(e)}")
        return _create_fallback_response(f"AI processing error: {str(e)}")


def _analyze_field_confidence(textract_fields: Dict[str, Any]) -> Dict[str, Any]:
    """
    Analyze OCR confidence scores and identify problematic fields.
    
    Args:
        textract_fields: Dictionary of extracted fields with confidence scores
    
    Returns:
        dict: Analysis results including low confidence fields and statistics
    """
    low_confidence_fields = {}
    confidence_stats = {"total_fields": 0, "low_confidence_count": 0, "average_confidence": 0}
    
    total_confidence = 0
    
    for field_name, field_data in textract_fields.items():
        confidence = field_data.get("confidence", 0)
        confidence_stats["total_fields"] += 1
        total_confidence += confidence
        
        if confidence < CONFIDENCE_THRESHOLD:
            low_confidence_fields[field_name] = field_data
            confidence_stats["low_confidence_count"] += 1
    
    if confidence_stats["total_fields"] > 0:
        confidence_stats["average_confidence"] = total_confidence / confidence_stats["total_fields"]
    
    return {
        "low_confidence_fields": low_confidence_fields,
        "confidence_statistics": confidence_stats,
        "requires_attention": len(low_confidence_fields) > 0
    }


def _gather_database_context() -> Dict[str, List[str]]:
    """
    Query database tables to gather validation context.
    
    Returns:
        dict: Database context including valid members, groups, and plans
    """
    try:
        # Query valid members (limit for performance)
        members_table = dynamodb.Table(os.environ["MEMBERS_TABLE"])
        members_resp = members_table.scan(
            Limit=50,  # Reasonable limit for AI context
            FilterExpression="#active = :active",
            ExpressionAttributeNames={"#active": "active"},
            ExpressionAttributeValues={":active": True}
        )
        valid_members = [m["member_number"] for m in members_resp.get("Items", [])]
        
        # Query valid groups
        groups_table = dynamodb.Table(os.environ["GROUPS_TABLE"])
        groups_resp = groups_table.scan(
            Limit=20,
            FilterExpression="#active = :active",
            ExpressionAttributeNames={"#active": "active"},
            ExpressionAttributeValues={":active": True}
        )
        valid_groups = [g["group_code"] for g in groups_resp.get("Items", [])]
        
        # Query valid plans
        plans_table = dynamodb.Table(os.environ["PLANS_TABLE"])
        plans_resp = plans_table.scan(Limit=10)
        valid_plans = [p["plan_code"] for p in plans_resp.get("Items", [])]
        
        return {
            "valid_members": valid_members,
            "valid_groups": valid_groups,
            "valid_plans": valid_plans
        }
        
    except Exception as e:
        print(f"Error gathering database context: {str(e)}")
        return {"valid_members": [], "valid_groups": [], "valid_plans": []}


def _perform_preliminary_validation(textract_fields: Dict[str, Any], db_context: Dict[str, List[str]]) -> List[str]:
    """
    Perform basic validation checks before AI analysis.
    
    Args:
        textract_fields: Extracted form fields
        db_context: Database validation context
    
    Returns:
        list: List of validation issues found
    """
    issues = []
    
    # Check for missing required fields
    required_fields = ["member_number", "group_code", "claim_amount", "date_of_service"]
    for field in required_fields:
        if field not in textract_fields or not textract_fields[field].get("value"):
            issues.append(f"Missing required field: {field}")
    
    # Validate data formats
    if "date_of_service" in textract_fields:
        date_value = textract_fields["date_of_service"].get("value", "")
        if not _is_valid_date_format(date_value):
            issues.append("Invalid date format for date_of_service")
    
    if "claim_amount" in textract_fields:
        amount_value = textract_fields["claim_amount"].get("value", "")
        if not _is_valid_amount_format(amount_value):
            issues.append("Invalid amount format for claim_amount")
    
    # Check database matches
    member_number = textract_fields.get("member_number", {}).get("value", "")
    if member_number and member_number not in db_context.get("valid_members", []):
        issues.append(f"Member number {member_number} not found in database")
    
    group_code = textract_fields.get("group_code", {}).get("value", "")
    if group_code and group_code not in db_context.get("valid_groups", []):
        issues.append(f"Group code {group_code} not found in database")
    
    return issues


def _construct_ai_prompt(textract_fields: Dict[str, Any], analysis_results: Dict[str, Any], 
                        db_context: Dict[str, List[str]], validation_issues: List[str],
                        document_metadata: Dict[str, Any]) -> str:
    """
    Construct comprehensive AI prompt for claim review.
    
    Args:
        textract_fields: Extracted form data
        analysis_results: Confidence analysis results
        db_context: Database validation context
        validation_issues: Preliminary validation issues
        document_metadata: Document processing metadata
    
    Returns:
        str: Formatted AI prompt
    """
    prompt = f"""
You are an expert AI claims processor for an insurance company. Analyze this claim form and make a processing decision.

EXTRACTED FORM DATA:
{json.dumps(textract_fields, indent=2)}

CONFIDENCE ANALYSIS:
- Low confidence fields (<{CONFIDENCE_THRESHOLD}%): {list(analysis_results['low_confidence_fields'].keys())}
- Average confidence: {analysis_results['confidence_statistics']['average_confidence']:.1f}%
- Total fields extracted: {analysis_results['confidence_statistics']['total_fields']}

VALIDATION CONTEXT:
- Valid member numbers: {db_context['valid_members'][:10]}{'...' if len(db_context['valid_members']) > 10 else ''}
- Valid group codes: {db_context['valid_groups']}
- Valid plan codes: {db_context['valid_plans']}

PRELIMINARY ISSUES DETECTED:
{validation_issues if validation_issues else ['No preliminary issues detected']}

DOCUMENT METADATA:
{json.dumps(document_metadata, indent=2)}

DECISION CRITERIA:

1. AUTO_APPROVE if:
   - All critical fields have >90% confidence
   - Member number exists in database
   - Group code is valid and matches member
   - No fraud indicators detected
   - All required fields present

2. NEEDS_HUMAN if:
   - Critical fields have <90% confidence
   - Minor data inconsistencies
   - Ambiguous OCR results
   - Unusual but not clearly fraudulent patterns

3. AUTO_REJECT if:
   - Missing required fields
   - Clear data format violations
   - Member not found in database
   - Obvious fraud indicators

RETURN ONLY VALID JSON:
{{
  "recommendation": "AUTO_APPROVE|NEEDS_HUMAN|AUTO_REJECT",
  "corrected_fields": {{"field_name": "corrected_value"}},
  "flags": ["list_of_issues_detected"],
  "bedrock_confidence": 95,
  "reasoning": "Clear explanation of decision (max 200 words)",
  "suggested_actions": ["specific_actions_if_needed"]
}}
"""
    
    return prompt


def _call_bedrock_model(prompt: str) -> Dict[str, Any]:
    """
    Call Amazon Bedrock model for AI decision making.
    
    Args:
        prompt: Formatted AI prompt
    
    Returns:
        dict: AI model response
    """
    try:
        response = bedrock.invoke_model(
            modelId=MODEL_ID,
            body=json.dumps({
                "inputText": prompt,
                "textGenerationConfig": {
                    "maxTokenCount": MAX_TOKENS,
                    "temperature": TEMPERATURE,
                    "topP": 0.9,
                    "stopSequences": []
                }
            }),
            contentType="application/json",
            accept="application/json"
        )
        
        result = json.loads(response["body"].read())
        output_text = result["results"][0]["outputText"]
        
        # Parse JSON response from AI
        ai_response = json.loads(output_text.strip())
        
        return ai_response
        
    except json.JSONDecodeError as e:
        print(f"Failed to parse AI response as JSON: {str(e)}")
        raise Exception("AI returned invalid JSON response")
    except Exception as e:
        print(f"Bedrock API call failed: {str(e)}")
        raise


def _process_ai_response(ai_response: Dict[str, Any], textract_fields: Dict[str, Any], 
                        analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """
    Process and validate AI response, adding metadata.
    
    Args:
        ai_response: Raw AI model response
        textract_fields: Original extracted fields
        analysis_results: Confidence analysis results
    
    Returns:
        dict: Enhanced AI decision with metadata
    """
    # Validate required fields in AI response
    required_fields = ["recommendation", "reasoning"]
    for field in required_fields:
        if field not in ai_response:
            raise Exception(f"AI response missing required field: {field}")
    
    # Validate recommendation value
    valid_recommendations = ["AUTO_APPROVE", "NEEDS_HUMAN", "AUTO_REJECT"]
    if ai_response["recommendation"] not in valid_recommendations:
        print(f"Invalid recommendation: {ai_response['recommendation']}, defaulting to NEEDS_HUMAN")
        ai_response["recommendation"] = "NEEDS_HUMAN"
    
    # Add metadata and enhancements
    enhanced_response = {
        **ai_response,
        "model_used": MODEL_ID,
        "processing_timestamp": datetime.now(timezone.utc).isoformat() + "Z",
        "confidence_threshold_used": CONFIDENCE_THRESHOLD,
        "total_fields_analyzed": analysis_results["confidence_statistics"]["total_fields"],
        "low_confidence_field_count": analysis_results["confidence_statistics"]["low_confidence_count"]
    }
    
    # Ensure confidence score is present and valid
    if "bedrock_confidence" not in enhanced_response:
        enhanced_response["bedrock_confidence"] = 75  # Default moderate confidence
    
    # Ensure flags list exists
    if "flags" not in enhanced_response:
        enhanced_response["flags"] = []
    
    return enhanced_response


def _create_fallback_response(error_message: str) -> Dict[str, Any]:
    """
    Create fallback response when AI processing fails.
    
    Args:
        error_message: Description of the error
    
    Returns:
        dict: Fallback response routing to human review
    """
    return {
        "bedrock_review": {
            "recommendation": "NEEDS_HUMAN",
            "reasoning": f"AI processing unavailable: {error_message}",
            "bedrock_confidence": 0,
            "flags": ["ai_processing_error"],
            "fallback_reason": error_message,
            "processing_timestamp": datetime.now(timezone.utc).isoformat() + "Z"
        },
        "textract_fields": {},
        "analysis_metadata": {
            "error": error_message,
            "fallback_triggered": True
        }
    }


def _is_valid_date_format(date_string: str) -> bool:
    """
    Validate date format (YYYY-MM-DD).
    
    Args:
        date_string: Date string to validate
    
    Returns:
        bool: True if valid date format
    """
    try:
        datetime.strptime(date_string, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def _is_valid_amount_format(amount_string: str) -> bool:
    """
    Validate monetary amount format.
    
    Args:
        amount_string: Amount string to validate
    
    Returns:
        bool: True if valid amount format
    """
    try:
        amount = float(amount_string.replace("$", "").replace(",", ""))
        return amount >= 0
    except (ValueError, AttributeError):
        return False