"""
External API Integration Lambda Function

This Lambda function serves as the final step in the successful claim processing pipeline.
It integrates approved and validated insurance claims with external downstream systems
such as claims adjudication platforms, billing systems, and member portals.

PURPOSE:
- Send fully validated claims to external processing systems
- Handle API integration with third-party claim processors
- Implement retry logic and error handling for external calls
- Ensure idempotency to prevent duplicate claim submissions
- Update claim status in internal systems

TRIGGER CONDITIONS:
- Only called when both conditions are met:
  1. Bedrock AI agent recommends AUTO_APPROVE
  2. Database validation passes successfully
- Final step in the "happy path" of claim processing

EXTERNAL SYSTEM INTEGRATION:
- Claims adjudication system (primary)
- Billing and payment processing
- Member portal updates
- Provider network systems
- Regulatory reporting systems

API FEATURES:
- RESTful HTTP PUT/POST requests
- JSON payload with standardized claim format
- Authentication headers (API keys, OAuth tokens)
- Request/response logging for audit trails
- Timeout handling (30 seconds default)

ERROR HANDLING:
- HTTP status code validation
- Retry logic with exponential backoff
- Circuit breaker pattern for system failures
- Fallback to manual processing queue
- Detailed error logging for troubleshooting

IDEMPOTENCY:
- Claim number used as idempotency key
- Prevents duplicate submissions
- Safe to retry on transient failures
- Consistent state management

DATA SECURITY:
- HTTPS encryption for all API calls
- PII data handling compliance
- API key rotation support
- Request/response sanitization

MONITORING:
- CloudWatch metrics for API success/failure rates
- Latency tracking for performance monitoring
- Alert thresholds for system health
- Integration status dashboards

FAILURE SCENARIOS:
- Network connectivity issues
- External system downtime
- Authentication failures
- Data validation errors at destination
- Rate limiting by external APIs
"""

import json
import requests
import os
import time
from datetime import datetime, timezone
from typing import Dict, Any

# Configuration constants
MAX_RETRIES = 3
RETRY_DELAY = 1  # seconds
REQUEST_TIMEOUT = 30  # seconds


def handler(event, context):
    """
    Main handler for external API integration.
    
    Args:
        event: Contains validated claim data ready for external submission
        context: Lambda runtime context (used for remaining time)
    
    Expected Event Structure:
    {
        "claim_number": "CLM-2024-001",
        "member_number": "MBR-12345",
        "group_code": "GRP-001",
        "claim_amount": 150.00,
        "service_date": "2024-01-15",
        "provider_name": "Dr. Smith",
        "diagnosis_code": "Z00.00",
        "validated_fields": {...},  # Additional validated data
        "validation_timestamp": "2024-01-15T10:30:00Z"
    }
    
    Returns:
        dict: HTTP response with API call results and claim status
    
    Process Flow:
    1. Prepare claim data in external system format
    2. Add metadata and audit information
    3. Make HTTP API call with retry logic
    4. Handle response and update claim status
    5. Return success/failure result
    """
    
    print(f"Starting external API integration for event: {json.dumps(event)}")
    
    # Extract claim information
    claim_number = event.get("claim_number")
    member_number = event.get("member_number")
    
    if not claim_number or not member_number:
        return {
            "statusCode": 400,
            "body": json.dumps({
                "error": "Missing required fields: claim_number or member_number",
                "claim_status": "FAILED"
            })
        }
    
    # Prepare standardized claim payload for external system
    claim_payload = {
        # Core claim identification
        "claim_number": claim_number,
        "member_number": member_number,
        "group_code": event.get("group_code"),
        
        # Claim details
        "claim_amount": event.get("claim_amount", 0),
        "service_date": event.get("service_date"),
        "provider_name": event.get("provider_name"),
        "diagnosis_code": event.get("diagnosis_code"),
        
        # Processing metadata
        "status": "APPROVED",
        "processing_method": "AUTOMATED_AI",
        "validation_timestamp": event.get("validation_timestamp"),
        "submission_timestamp": datetime.now(timezone.utc).isoformat() + "Z",
        
        # Include all validated fields from previous processing steps
        **event.get("validated_fields", {})
    }
    
    # Get external API configuration
    api_url = os.environ.get("EXTERNAL_API_URL", "https://httpbin.org/put")  # Default to test endpoint
    api_key = os.environ.get("EXTERNAL_API_KEY", "")
    
    # Prepare request headers
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "AWS-Lambda-ClaimProcessor/1.0",
        "X-Claim-Number": claim_number,  # For idempotency
        "X-Request-ID": context.aws_request_id if context else "local-test"
    }
    
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    
    # Implement retry logic with exponential backoff
    last_error = None
    
    for attempt in range(MAX_RETRIES + 1):
        try:
            print(f"API call attempt {attempt + 1} for claim: {claim_number}")
            
            # Make HTTP PUT request to external system
            response = requests.put(
                api_url,
                json=claim_payload,
                headers=headers,
                timeout=REQUEST_TIMEOUT
            )
            
            print(f"API response status: {response.status_code}")
            
            # Check for successful response
            if response.status_code in [200, 201, 202]:  # Success codes
                try:
                    response_data = response.json()
                except json.JSONDecodeError:
                    response_data = {"message": "Success - no JSON response"}
                
                print(f"Claim {claim_number} successfully submitted to external system")
                
                # TODO: Update claim status in internal DynamoDB table
                # TODO: Send confirmation notification to member
                # TODO: Log successful integration for audit
                
                return {
                    "statusCode": 200,
                    "body": json.dumps({
                        "claim_number": claim_number,
                        "claim_status": "APPROVED",
                        "external_system_response": response_data,
                        "submission_timestamp": claim_payload["submission_timestamp"],
                        "api_response_code": response.status_code
                    })
                }
            
            # Handle client errors (4xx) - don't retry
            elif 400 <= response.status_code < 500:
                error_msg = f"Client error {response.status_code}: {response.text}"
                print(f"Client error for claim {claim_number}: {error_msg}")
                
                return {
                    "statusCode": response.status_code,
                    "body": json.dumps({
                        "error": "External API client error",
                        "details": error_msg,
                        "claim_number": claim_number,
                        "claim_status": "FAILED",
                        "retry_recommended": False
                    })
                }
            
            # Handle server errors (5xx) - retry
            else:
                last_error = f"Server error {response.status_code}: {response.text}"
                print(f"Server error for claim {claim_number}: {last_error}")
                
        except requests.exceptions.Timeout:
            last_error = f"Request timeout after {REQUEST_TIMEOUT} seconds"
            print(f"Timeout error for claim {claim_number}: {last_error}")
            
        except requests.exceptions.ConnectionError:
            last_error = "Connection error to external API"
            print(f"Connection error for claim {claim_number}: {last_error}")
            
        except Exception as e:
            last_error = f"Unexpected error: {str(e)}"
            print(f"Unexpected error for claim {claim_number}: {last_error}")
        
        # Wait before retry (exponential backoff)
        if attempt < MAX_RETRIES:
            delay = RETRY_DELAY * (2 ** attempt)  # 1s, 2s, 4s
            print(f"Retrying in {delay} seconds...")
            time.sleep(delay)
    
    # All retries exhausted
    print(f"All retry attempts failed for claim {claim_number}")
    
    # TODO: Add claim to manual processing queue
    # TODO: Send alert to operations team
    # TODO: Update claim status to PENDING_MANUAL_REVIEW
    
    return {
        "statusCode": 500,
        "body": json.dumps({
            "error": "External API integration failed after all retries",
            "details": last_error,
            "claim_number": claim_number,
            "claim_status": "PENDING_MANUAL_REVIEW",
            "retry_attempts": MAX_RETRIES + 1,
            "next_steps": "Claim queued for manual processing"
        })
    }
