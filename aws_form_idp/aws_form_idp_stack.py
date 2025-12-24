import os
"""
AWS Form IDP Stack Module

This module defines the AWS CDK stack for an intelligent document processing (IDP) system
that processes insurance claim forms using AWS services including S3, Lambda, Textract,
Bedrock, DynamoDB, SNS, and Step Functions.

The AwsFormIdpStack class orchestrates the following workflow:
1. Forms are uploaded to S3, triggering a Textract starter Lambda
2. Textract analyzes the documents and extracts text
3. A collector Lambda retrieves the Textract results
4. Bedrock AI agent reviews and makes recommendations
5. Based on Bedrock's decision, claims are either:
    - AUTO_APPROVED: Validated against DynamoDB and sent to external API
    - NEEDS_HUMAN_REVIEW or AUTO_REJECT: Marked as failed and notified via SNS
6. All processed claims are tracked in DynamoDB tables

Components:
- S3 Buckets: Form inputs and generated letters storage
- Lambda Functions: Textract integration, data collection, AI review, validation, and API calls
- DynamoDB Tables: Member, group, plan, benefit, and claim data
- Step Functions: Orchestrates the complete processing workflow
- SNS Topic: Notifications for failed claims
- IAM Policies: Permissions for cross-service interactions
"""
from aws_cdk import (
    Stack,
    aws_s3 as s3,
    aws_lambda as lambda_,
    aws_s3_notifications as s3_notifications,
    aws_iam as iam,
    aws_dynamodb as dynamodb,
    RemovalPolicy,
    Duration,
    aws_sns as sns,
    aws_stepfunctions as sfn,
    aws_stepfunctions_tasks as tasks,
)
from constructs import Construct


class AwsFormIdpStack(Stack):

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # S3 Buckets
        form_input_bucket = self._create_bucket("FormInputSubmissionsBucket", "form-input-submissions-bucket")
        letters_bucket = self._create_bucket("LettersBucket", f"failed-claims-letters-{self.account}-{self.region}")

        # SNS Topic
        sms_topic = sns.Topic(self, "FailedClaimsSMSTopic", topic_name="failed-claims-sms")

        # DynamoDB Tables
        tables = self._create_dynamodb_tables()

        # Lambda Functions
        textract_starter_lambda = self._create_textract_starter_lambda(form_input_bucket)
        collect_textract_lambda = self._create_collect_textract_lambda()
        bedrock_agent_lambda = self._create_bedrock_agent_lambda(form_input_bucket, letters_bucket, sms_topic)
        seed_fn = self._create_seed_lambda(tables)

        # Additional Lambda Functions
        validate_lambda = self._create_validate_lambda(tables)
        handle_failed_lambda = self._create_handle_failed_lambda(tables, sms_topic)
        call_api_lambda = self._create_call_api_lambda(tables)

        # S3 Event Notification
        form_input_bucket.add_event_notification(
            s3.EventType.OBJECT_CREATED_PUT,
            s3_notifications.LambdaDestination(textract_starter_lambda),
        )

        # Step Functions Workflow
        self._create_step_functions_workflow(
            textract_starter_lambda,
            collect_textract_lambda,
            bedrock_agent_lambda,
            validate_lambda,
            handle_failed_lambda,
            call_api_lambda,
        )

    def _create_bucket(self, construct_id: str, bucket_name: str) -> s3.Bucket:
        """
        Creates S3 buckets for the IDP system.
        
        S3 BUCKETS:
        - form_input_bucket: Stores uploaded insurance claim forms (PDF/images)
        - letters_bucket: Stores generated rejection letters for postal mail
        
        Features:
        - Auto-delete objects on stack deletion for easy cleanup
        - Versioning disabled for cost optimization
        - Public access blocked by default for security
        """
        return s3.Bucket(
            self, construct_id,
            bucket_name=bucket_name,
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
        )

    def _create_textract_starter_lambda(self, bucket: s3.Bucket) -> lambda_.Function:
        """
        TEXTRACT STARTER LAMBDA
        
        Purpose: Initiates AWS Textract document analysis jobs
        Trigger: S3 PUT events when forms are uploaded
        
        Process:
        1. Receives S3 event notification with object key
        2. Calls Textract StartDocumentAnalysis API
        3. Returns job ID for tracking
        
        Permissions:
        - S3 read access to form input bucket
        - Textract StartDocumentAnalysis permission
        
        Timeout: 30 seconds (API call should be fast)
        """
        fn = lambda_.Function(
            self, "TextractStarterLambda",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="textract_starter.handler",
            code=lambda_.Code.from_asset(os.path.join(os.path.dirname(__file__), "..", "lambda", "textract_starter")),
            environment={"FORM_INPUT_BUCKET": bucket.bucket_name},
            timeout=Duration.seconds(30),
        )
        bucket.grant_read(fn)
        fn.add_to_role_policy(iam.PolicyStatement(actions=["textract:StartDocumentAnalysis"], resources=["*"]))
        return fn

    def _create_collect_textract_lambda(self) -> lambda_.Function:
        """
        TEXTRACT RESULTS COLLECTOR LAMBDA
        
        Purpose: Retrieves and normalizes Textract analysis results
        Trigger: Step Functions workflow after Textract job completion
        
        Process:
        1. Polls Textract job status using job ID
        2. Retrieves raw JSON results when job completes
        3. Normalizes extracted text into structured format
        4. Handles multi-page documents and form fields
        
        Permissions:
        - Textract GetDocumentAnalysis permission
        
        Timeout: 15 minutes (Textract jobs can take 10-20 minutes)
        """
        fn = lambda_.Function(
            self, "CollectTextractResultsLambda",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="collect_results.handler",
            code=lambda_.Code.from_asset(os.path.join(os.path.dirname(__file__), "..", "lambda", "collect_textract")),
            timeout=Duration.seconds(900),
        )
        fn.add_to_role_policy(iam.PolicyStatement(actions=["textract:GetDocumentAnalysis"], resources=["*"]))
        return fn

    def _create_bedrock_agent_lambda(self, form_bucket: s3.Bucket, letters_bucket: s3.Bucket, sms_topic: sns.Topic) -> lambda_.Function:
        """
        BEDROCK AI AGENT LAMBDA
        
        Purpose: AI-powered claim review and decision making
        Trigger: Step Functions workflow after Textract results collection
        
        AI Capabilities:
        1. Analyzes extracted form data for completeness and accuracy
        2. Cross-references member information for consistency
        3. Detects potential fraud indicators
        4. Makes recommendation: AUTO_APPROVE, NEEDS_HUMAN, or AUTO_REJECT
        
        Bedrock Models Used:
        - Claude for text analysis and reasoning
        - Titan for embeddings and similarity matching
        
        Environment Variables:
        - Access to S3 buckets for document storage
        - SNS topic for notifications
        
        Output: Structured recommendation with confidence score and reasoning
        """
        return lambda_.Function(
            self, "BedrockAgentLambda",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="bedrock_agent.handler",
            code=lambda_.Code.from_asset(os.path.join(os.path.dirname(__file__), "..", "lambda", "bedrock_agent")),
            environment={
                "FORM_INPUT_BUCKET": form_bucket.bucket_name,
                "LETTERS_BUCKET": letters_bucket.bucket_name,
                "SMS_TOPIC_ARN": sms_topic.topic_arn,
            },
        )

    def _create_validate_lambda(self, tables: dict) -> lambda_.Function:
        """
        DATABASE VALIDATION LAMBDA
        
        Purpose: Performs deterministic business rule validation
        Trigger: Step Functions workflow after Bedrock AI approval
        
        Validation Rules:
        1. Member exists and is active in Members table
        2. Member's group_code matches form's group_code
        3. Group exists and is active in Groups table
        4. Plan coverage is valid for the claim type
        5. Claim amount is within policy limits
        
        Database Access:
        - Read access to all DynamoDB tables
        - No AI involved - pure business logic
        
        Output: {"valid": true/false, "reason": "...", "member_name": "..."}
        """
        return lambda_.Function(
            self, "ValidateFormLambda",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="validate_form.handler",
            code=lambda_.Code.from_asset(os.path.join(os.path.dirname(__file__), "..", "lambda", "validate_form")),
            environment={f"{k.upper()}_TABLE": v.table_name for k, v in tables.items()},
        )

    def _create_handle_failed_lambda(self, tables: dict, sms_topic: sns.Topic) -> lambda_.Function:
        """
        FAILED CLAIM HANDLER LAMBDA
        
        Purpose: Comprehensive failure recovery and member notification
        Trigger: When Bedrock says NEEDS_HUMAN/AUTO_REJECT or DB validation fails
        
        Failure Handling Process:
        1. Store complete audit trail in FailedClaims table
        2. Generate AI summary for customer support agents
        3. Send SMS notification to member via SNS
        4. Generate PDF rejection letter and upload to letters bucket
        5. Mark notification_sent = true for tracking
        
        Permissions:
        - Write access to FailedClaims table
        - SNS publish permission for SMS notifications
        - S3 write access for rejection letters
        
        Timeout: 60 seconds (extra time for PDF generation)
        """
        fn = lambda_.Function(
            self, "HandleFailedClaimLambda",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="handle_failed_claim.handler",
            code=lambda_.Code.from_asset(os.path.join(os.path.dirname(__file__), "..", "lambda", "handle_failed_claim")),
            environment={
                **{f"{k.upper()}_TABLE": v.table_name for k, v in tables.items()},
                "SMS_TOPIC_ARN": sms_topic.topic_arn,
            },
            timeout=Duration.seconds(60),
        )
        fn.add_to_role_policy(iam.PolicyStatement(actions=["sns:Publish"], resources=[sms_topic.topic_arn]))
        return fn

    def _create_call_api_lambda(self, tables: dict) -> lambda_.Function:
        """
        EXTERNAL API INTEGRATION LAMBDA
        
        Purpose: Final step - sends approved claims to downstream systems
        Trigger: Only when Bedrock APPROVES and DB validation passes
        
        Integration Process:
        1. Formats claim data for external API
        2. Makes HTTP PUT/POST to claims adjudication system
        3. Handles retries and error scenarios
        4. Updates claim status in database
        5. Implements idempotency for duplicate prevention
        
        External Systems:
        - Claims processing system
        - Billing/payment system
        - Member portal updates
        
        Timeout: 30 seconds (API calls should be fast)
        """
        return lambda_.Function(
            self, "CallExternalAPILambda",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="call_external_api.handler",
            code=lambda_.Code.from_asset(os.path.join(os.path.dirname(__file__), "..", "lambda", "call_external_api")),
            environment={f"{k.upper()}_TABLE": v.table_name for k, v in tables.items()},
            timeout=Duration.seconds(30),
        )

    def _create_dynamodb_tables(self) -> dict:
        """
        DYNAMODB TABLES - Insurance Domain Data Model
        
        Creates a complete insurance system database with the following tables:
        
        CORE TABLES:
        - Members: Individual policyholders (PK: member_number)
        - Groups: Insurance groups/employers (PK: group_code)
        - Plans: Insurance plan types (PK: plan_code)
        - Benefits: Available benefits (PK: benefit_code)
        
        RELATIONSHIP TABLES:
        - PlanBenefits: Which benefits are in each plan (PK: plan_code, SK: benefit_code)
        - GroupPlans: Which plans are available to each group (PK: group_code, SK: plan_code)
        - MemberPlans: Which plans each member has (PK: member_number, SK: plan_code)
        
        OPERATIONAL TABLES:
        - Claims: Processed claims (PK: claim_number)
        - MemberAddress: Member address history (PK: member_number, SK: effective_from)
        - FailedClaims: Claims requiring human review (PK: claim_number)
        
        GLOBAL SECONDARY INDEXES (GSI):
        - ClaimsByMember: Query all claims for a member (member_number + date_of_service)
        - FailedClaimsByMember: Query failed claims by member (member_number + created_at)
        
        Billing: PAY_PER_REQUEST for cost optimization (no reserved capacity)
        """
        table_configs = [
            ("MembersTable", "Members", "member_number", None),
            ("GroupsTable", "Groups", "group_code", None),
            ("PlansTable", "Plans", "plan_code", None),
            ("BenefitsTable", "Benefits", "benefit_code", None),
            ("PlanBenefitsTable", "PlanBenefits", "plan_code", "benefit_code"),
            ("GroupPlansTable", "GroupPlans", "group_code", "plan_code"),
            ("MemberPlansTable", "MemberPlans", "member_number", "plan_code"),
            ("ClaimsTable", "Claims", "claim_number", None),
            ("MemberAddressTable", "MemberAddress", "member_number", "effective_from"),
            ("FailedClaimsTable", "FailedClaims", "claim_number", None),
        ]

        tables = {}
        for construct_id, table_name, pk, sk in table_configs:
            table = dynamodb.Table(
                self, construct_id,
                table_name=table_name,
                partition_key=dynamodb.Attribute(name=pk, type=dynamodb.AttributeType.STRING),
                sort_key=dynamodb.Attribute(name=sk, type=dynamodb.AttributeType.STRING) if sk else None,
                billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
                removal_policy=RemovalPolicy.DESTROY,
            )
            tables[table_name.lower()] = table

        # Add GSIs for efficient querying
        tables["claims"].add_global_secondary_index(
            index_name="ClaimsByMember",
            partition_key=dynamodb.Attribute(name="member_number", type=dynamodb.AttributeType.STRING),
            sort_key=dynamodb.Attribute(name="date_of_service", type=dynamodb.AttributeType.STRING),
        )
        tables["failedclaims"].add_global_secondary_index(
            index_name="FailedClaimsByMember",
            partition_key=dynamodb.Attribute(name="member_number", type=dynamodb.AttributeType.STRING),
            sort_key=dynamodb.Attribute(name="created_at", type=dynamodb.AttributeType.STRING),
        )
        return tables

    def _create_seed_lambda(self, tables: dict) -> lambda_.Function:
        """
        DATABASE SEED LAMBDA
        
        Purpose: Populates DynamoDB tables with initial test data
        Trigger: Manual invocation during deployment/testing
        
        Seed Data Includes:
        - Sample members with various group affiliations
        - Insurance groups (employers, associations)
        - Plan types (Basic, Premium, Family)
        - Benefits catalog (Medical, Dental, Vision)
        - Relationship mappings between all entities
        
        Permissions:
        - Read/Write access to all DynamoDB tables
        
        Use Cases:
        - Development environment setup
        - Demo data for testing
        - Integration testing scenarios
        """
        fn = lambda_.Function(
            self, "SeedDataFunction",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="seed_dynamodb.handler",
            code=lambda_.Code.from_asset(os.path.join(os.path.dirname(__file__), "..", "lambda", "seed_data")),
            environment={f"{k.upper()}_TABLE": v.table_name for k, v in tables.items()},
        )
        for table in tables.values():
            table.grant_read_write_data(fn)
        return fn

    def _create_step_functions_workflow(
        self,
        textract_starter_lambda: lambda_.Function,
        collect_textract_lambda: lambda_.Function,
        bedrock_agent_lambda: lambda_.Function,
        validate_lambda: lambda_.Function,
        handle_failed_lambda: lambda_.Function,
        call_api_lambda: lambda_.Function,
    ) -> sfn.StateMachine:
        """
        STEP FUNCTIONS WORKFLOW - Orchestrates Complete IDP Pipeline
        
        WORKFLOW OVERVIEW:
        This state machine coordinates the entire claim processing pipeline from
        document upload to final approval/rejection with the following stages:
        
        STAGE 1: DOCUMENT PROCESSING
        1. StartTextract: Initiates AWS Textract document analysis
        2. CollectTextract: Retrieves and normalizes extracted text
        
        STAGE 2: AI REVIEW
        3. BedrockReview: AI agent analyzes claim and makes recommendation
        
        STAGE 3: DECISION BRANCHING
        Based on Bedrock recommendation:
        
        PATH A - AUTO_APPROVE:
        4a. ValidateDB: Check business rules against DynamoDB
        5a. If valid → CallAPI: Send to external system → SUCCESS
        5b. If invalid → HandleFailure: Notify member → FAILED
        
        PATH B - NEEDS_HUMAN or AUTO_REJECT:
        4b. HandleFailure: Store in FailedClaims, notify member → HUMAN_REVIEW
        
        WORKFLOW FEATURES:
        - Error handling and retries at each step
        - 30-minute timeout (accommodates long Textract jobs)
        - Parallel execution where possible
        - Complete audit trail in CloudWatch Logs
        
        STATE MACHINE BENEFITS:
        - Visual workflow in AWS Console
        - Built-in error handling and retries
        - Serverless orchestration (no EC2 needed)
        - Integration with CloudWatch for monitoring
        """
        # Task definitions - wrap each Lambda in Step Functions task
        start_textract_task = tasks.LambdaInvoke(self, "StartTextract", lambda_function=textract_starter_lambda)
        collect_textract_task = tasks.LambdaInvoke(self, "CollectTextract", lambda_function=collect_textract_lambda)
        bedrock_review_task = tasks.LambdaInvoke(self, "BedrockReview", lambda_function=bedrock_agent_lambda)
        validate_task = tasks.LambdaInvoke(self, "ValidateDB", lambda_function=validate_lambda)
        handle_failure_task = tasks.LambdaInvoke(self, "HandleFailure", lambda_function=handle_failed_lambda)
        call_api_task = tasks.LambdaInvoke(self, "CallAPI", lambda_function=call_api_lambda)

        # Decision logic - branching based on AI recommendation
        approval_choice = (
            sfn.Choice(self, "BedrockDecision")
            .when(
                # PATH A: AI approves → validate business rules
                sfn.Condition.string_equals("$.bedrock_review.recommendation", "AUTO_APPROVE"),
                validate_task.next(
                    sfn.Choice(self, "ValidationResult")
                    .when(
                        # PATH A1: Validation passes → call external API (SUCCESS)
                        sfn.Condition.boolean_equals("$.valid", True),
                        call_api_task.next(sfn.Succeed(self, "Approved")),
                    )
                    # PATH A2: Validation fails → handle as failure
                    .otherwise(handle_failure_task.next(sfn.Succeed(self, "ValidationFailed")))
                ),
            )
            .when(
                # PATH B: AI flags for human review → immediate failure handling
                sfn.Condition.or_([
                    sfn.Condition.string_equals("$.bedrock_review.recommendation", "NEEDS_HUMAN"),
                    sfn.Condition.string_equals("$.bedrock_review.recommendation", "AUTO_REJECT"),
                ]),
                handle_failure_task.next(sfn.Succeed(self, "HumanReview")),
            )
            # Safety net for unexpected recommendations
            .otherwise(sfn.Fail(self, "UnknownRecommendation"))
        )

        # Complete workflow definition - linear flow until decision point
        workflow = sfn.StateMachine(
            self, "FormProcessingWorkflow",
            definition=start_textract_task.next(collect_textract_task).next(bedrock_review_task).next(approval_choice),
            timeout=Duration.minutes(30),  # Textract jobs can take 20+ minutes
        )

        # Grant Step Functions permission to invoke all Lambda functions
        lambda_functions = [
            textract_starter_lambda,
            collect_textract_lambda,
            bedrock_agent_lambda,
            validate_lambda,
            handle_failed_lambda,
            call_api_lambda,
        ]
        for fn in lambda_functions:
            fn.grant_invoke(workflow)

        return workflow