"""
Textract Starter Lambda Function

This Lambda function serves as the entry point for the intelligent document processing (IDP) pipeline.
It is triggered by S3 PUT events when insurance claim forms are uploaded to the form input bucket.

FUNCTIONALITY:
- Receives S3 event notifications containing bucket name and object key
- Initiates asynchronous AWS Textract document analysis jobs
- Extracts both FORMS and TABLES data from uploaded documents
- Returns job ID for tracking and subsequent result collection

TRIGGER:
- S3 PUT events from form-input-submissions-bucket
- Supports PDF, PNG, JPEG, and TIFF file formats
- Automatically processes multiple files if uploaded simultaneously

TEXTRACT FEATURES:
- FORMS: Extracts key-value pairs from form fields
- TABLES: Extracts tabular data with row/column structure
- Asynchronous processing for large documents
- Built-in OCR for scanned documents

ERROR HANDLING:
- Logs all events and responses for debugging
- URL-decodes S3 object keys to handle special characters
- Graceful handling of malformed events

OUTPUT:
- HTTP 200 status with success message
- Textract job ID logged for downstream processing
- Event details logged to CloudWatch for audit trail
"""

import json
import urllib.parse
import boto3

# Initialize Textract client outside handler for connection reuse
textract = boto3.client("textract")

def handler(event, context):
    """
    Main handler function for Textract starter Lambda.
    
    Args:
        event: S3 PUT event containing Records array with bucket/object info
        context: Lambda runtime context (unused)
    
    Returns:
        dict: HTTP response with status code and success message
    
    Process Flow:
    1. Parse S3 event records to extract bucket name and object key
    2. URL-decode object key to handle special characters
    3. Call Textract StartDocumentAnalysis API with FORMS and TABLES features
    4. Log job ID for tracking by downstream Lambda functions
    5. Return success response
    """
    print("Textract event starter lambda invoked", json.dumps(event))

    # Process each S3 object from the event (supports batch uploads)
    for record in event.get("Records", []):
        s3_info = record.get("s3", {})
        bucket_name = s3_info.get("bucket", {}).get("name")
        object_key = s3_info.get("object", {}).get("key")
        
        # URL-decode key to handle spaces, special characters, etc.
        object_key = urllib.parse.unquote_plus(object_key)
        print(f"Processing new document: {bucket_name}/{object_key}")

        # Start asynchronous Textract analysis job
        # FORMS: Extracts key-value pairs from form fields
        # TABLES: Extracts structured tabular data
        response = textract.start_document_analysis(
            DocumentLocation={
                "S3Object": {
                    "Bucket": bucket_name,
                    "Name": object_key
                }
            },
            FeatureTypes=["FORMS", "TABLES"]  # Enable both form and table extraction
        )
        
        job_id = response['JobId']
        print(f"Started Textract job: {job_id} for document: {object_key}")
        
        # TODO: Store job_id in DynamoDB or pass to Step Functions for tracking
        # This allows the collect_textract_lambda to retrieve results later

    return {
        "statusCode": 200,
        "body": json.dumps({
            "message": "Textract analysis jobs started successfully",
            "processed_documents": len(event.get("Records", []))
        })
    }