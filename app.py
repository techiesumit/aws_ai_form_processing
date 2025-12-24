#!/usr/bin/env python3
"""
AWS Form IDP Application Entry Point

This is the main entry point for the AWS CDK application that deploys the
intelligent document processing (IDP) system for insurance claim forms.

APPLICATION OVERVIEW:
The AWS Form IDP system is a serverless, AI-powered solution that automates
the processing of insurance claim forms using the following AWS services:

- Amazon S3: Document storage (input forms and generated letters)
- AWS Lambda: Serverless compute for processing logic
- Amazon Textract: OCR and form data extraction
- Amazon Bedrock: AI-powered claim review and decision making
- Amazon DynamoDB: NoSQL database for member and claim data
- AWS Step Functions: Workflow orchestration
- Amazon SNS: Notifications for failed claims

WORKFLOW SUMMARY:
1. Insurance claim forms (PDF/images) are uploaded to S3
2. Textract extracts text and form data using OCR
3. Bedrock AI agent analyzes the claim and makes recommendations
4. Database validation ensures member eligibility and data integrity
5. Approved claims are sent to external processing systems
6. Failed claims trigger member notifications and human review

DEPLOYMENT:
This CDK application can be deployed to any AWS account and region.
It automatically detects the target environment from CDK_DEFAULT_ACCOUNT
and CDK_DEFAULT_REGION environment variables.

COMMANDS:
- cdk deploy: Deploy the stack to AWS
- cdk synth: Generate CloudFormation template
- cdk diff: Compare deployed stack with current code
- cdk destroy: Remove all resources from AWS

ENVIRONMENT CONFIGURATION:
The application supports environment-agnostic deployment but can be
customized for specific AWS accounts and regions by setting:
- CDK_DEFAULT_ACCOUNT: Target AWS account ID
- CDK_DEFAULT_REGION: Target AWS region (e.g., us-east-1)

RESOURCE NAMING:
All resources are prefixed with the stack name "AwsFormIdpStack" to
avoid naming conflicts and enable easy identification in the AWS console.

SECURITY:
- All resources follow AWS security best practices
- IAM roles use least-privilege access principles
- S3 buckets block public access by default
- DynamoDB tables use encryption at rest
- Lambda functions run in isolated execution environments

COST OPTIMIZATION:
- DynamoDB uses pay-per-request billing
- Lambda functions have optimized memory and timeout settings
- S3 lifecycle policies for automatic cleanup
- Step Functions charged per state transition

MONITORING:
- CloudWatch Logs for all Lambda functions
- CloudWatch Metrics for performance monitoring
- X-Ray tracing for distributed request tracking
- CloudTrail for API call auditing
"""

import os
import aws_cdk as cdk
from aws_form_idp.aws_form_idp_stack import AwsFormIdpStack


# Initialize CDK application
app = cdk.App()

# Environment detection and configuration
# CDK can automatically detect the target AWS account and region
# from environment variables or AWS CLI configuration
kwargs = {}
account = os.getenv('CDK_DEFAULT_ACCOUNT')
region = os.getenv('CDK_DEFAULT_REGION')

if account and region:
    # Use explicit account and region if provided
    kwargs['env'] = cdk.Environment(account=account, region=region)
    print(f"Deploying to account {account} in region {region}")
else:
    # Environment-agnostic deployment
    print("Deploying in environment-agnostic mode")
    print("Set CDK_DEFAULT_ACCOUNT and CDK_DEFAULT_REGION for targeted deployment")

# Create the main IDP stack
# This stack contains all the AWS resources needed for the
# intelligent document processing pipeline
AwsFormIdpStack(
    app, 
    "AwsFormIdpStack",
    description="Intelligent Document Processing system for insurance claim forms using AI and serverless technologies",
    
    # Environment configuration
    # If env is not specified, the stack will be environment-agnostic
    # and can be deployed to any AWS account/region combination
    **kwargs
)

# Synthesize the CDK application
# This generates the CloudFormation template that will be deployed to AWS
app.synth()
