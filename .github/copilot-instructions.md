# AI Coding Agent Instructions for AWS Form IDP Project

## Project Overview
This is an AWS CDK Python project implementing an AI-powered Intelligent Document Processing (IDP) system for insurance claim forms. The system processes uploaded forms through Textract OCR, Bedrock AI review, database validation, and external API integration using Step Functions orchestration.

## Architecture & Data Flow
**Core Workflow:**
1. Forms uploaded to S3 trigger Textract analysis
2. Bedrock AI agent reviews extracted data and recommends: `AUTO_APPROVE`, `NEEDS_HUMAN`, or `AUTO_REJECT`
3. Auto-approved claims undergo database validation against member/group/plan data
4. Valid claims call external APIs; invalid/failing claims trigger comprehensive failure handling (SMS, PDF letters, audit logging)

**Key Components:**
- **S3 Buckets**: `form-input-submissions-bucket` (inputs), `failed-claims-letters-{account}-{region}` (PDF outputs)
- **Lambda Functions**: 7 specialized functions in `lambda/` directory
- **DynamoDB**: 10 tables with complex relationships (members → groups → plans → benefits)
- **Step Functions**: Orchestrates the entire workflow with conditional branching
- **SNS**: SMS notifications for failed claims

## Critical Developer Workflows

### Environment Setup
```bash
# Always activate virtualenv first (Windows)
source.bat  # or .venv\Scripts\activate.bat

# Install dependencies
pip install -r requirements.txt

# CDK commands require active venv
cdk synth    # Generate CloudFormation
cdk deploy   # Deploy to AWS
cdk diff     # Compare changes
```

### Testing & Validation
```bash
# Run unit tests (CDK assertions)
python -m pytest tests/unit/

# Seed test data (manual Lambda invocation)
# Call seed_data Lambda to populate DynamoDB tables
```

### Local Development
- Lambda code lives in `lambda/{function_name}/` directories
- Each Lambda has a single `handler.py` file with `def handler(event, context):`
- Environment variables pass table names (e.g., `MEMBERS_TABLE`, `CLAIMS_TABLE`)
- Use `boto3` clients/resources for AWS service interactions

## Code Patterns & Conventions

### Lambda Handler Structure
```python
import json
import os
import boto3

# Initialize clients at module level
dynamodb = boto3.resource("dynamodb")

def handler(event, context):
    """Docstring describing purpose and expected event structure"""
    # Parse event data
    member_number = event.get("member_number")
    
    # Access tables via environment variables
    table = dynamodb.Table(os.environ["MEMBERS_TABLE"])
    
    # Business logic
    response = table.get_item(Key={"member_number": member_number})
    
    # Return structured response
    return {
        "valid": True,
        "member_name": f"{item['first_name']} {item['last_name']}"
    }
```

### DynamoDB Data Model
**Core Entities:**
- `Members` (PK: member_number) - Member info + group_code
- `Groups` (PK: group_code) - Employer/association data  
- `Plans` (PK: plan_code) - Insurance plan details
- `Benefits` (PK: benefit_code) - Available services

**Relationship Tables:**
- `MemberPlans` (PK: member_number, SK: plan_code)
- `GroupPlans` (PK: group_code, SK: plan_code) 
- `PlanBenefits` (PK: plan_code, SK: benefit_code)

**Operational Tables:**
- `Claims` (PK: claim_number) - Processed claims
- `FailedClaims` (PK: claim_number) - Failed claims with audit trail
- `MemberAddress` (PK: member_number, SK: effective_from) - Address history

**GSIs for Queries:**
- `ClaimsByMember` - Query claims by member + date
- `FailedClaimsByMember` - Query failures by member + timestamp

### Event Structures
**Textract Starter (S3 Event):**
```json
{
  "Records": [{
    "s3": {
      "bucket": {"name": "bucket-name"},
      "object": {"key": "form.pdf"}
    }
  }]
}
```

**Validation Event:**
```json
{
  "member_number": "MEM001",
  "group_code": "GRP-OM-001",
  "claim_amount": 150.00
}
```

**Bedrock Review Response:**
```json
{
  "recommendation": "AUTO_APPROVE",
  "confidence": 0.95,
  "reasoning": "All fields present, amounts reasonable"
}
```

### Error Handling
- Lambda timeouts: Textract collector (15min), PDF generation (60s), others (30s)
- Use try/catch for boto3 calls, log errors with `print()` for CloudWatch
- Failed claims stored in `FailedClaims` table with full context for debugging

## Integration Points
- **Textract**: `StartDocumentAnalysis` with FORMS+TABLES features
- **Bedrock**: Claude/Titan models for AI review (implementation in bedrock_agent Lambda)
- **External API**: HTTP calls to claims adjudication system (idempotent design)
- **SNS**: SMS notifications for member communication
- **S3**: Form storage + PDF letter generation

## Common Pitfalls
- **Environment Variables**: Always use `os.environ["TABLE_NAME"]` for DynamoDB tables
- **Event Parsing**: Handle missing keys gracefully with `.get()` methods
- **DynamoDB Queries**: Use GSIs for efficient member-based lookups
- **Step Functions**: Workflow branches on string values like `"AUTO_APPROVE"`
- **CDK Deployment**: Requires active virtualenv; use `cdk diff` before deploy

## Key Files to Reference
- `aws_form_idp/aws_form_idp_stack.py` - Complete infrastructure definition
- `lambda/validate_form/validate_form.py` - Business rule validation example  
- `lambda/seed_data/seed_dynamodb.py` - Data model and relationships
- `UseCase.md` - High-level workflow description</content>
<parameter name="filePath">d:\CodePractice\aws-code\aws_form_idp\.github\copilot-instructions.md