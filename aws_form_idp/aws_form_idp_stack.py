from aws_cdk import (
    # Duration,
    Stack,
    aws_s3 as s3,
    aws_lambda as lambda_,
    aws_s3_notifications as s3_notifications,
    aws_iam as iam,
    aws_dynamodb as dynamodb,
    RemovalPolicy,
    # aws_sqs as sqs,
)
from constructs import Construct
import os   


class AwsFormIdpStack(Stack):

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        #create S3 bucket to store form submissions
        form_input_bucket = s3.Bucket(
            self, 
            "FormInputSubmissionsBucket",
            bucket_name="form-input-submissions-bucket",
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True
        )

        # Lambda function to start Textract job for each form submission
        textract_starter_lambda = lambda_.Function(
            self,
            "TextractStarterLambda",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="textract_starter.handler",
            code=lambda_.Code.from_asset(os.path.join(os.path.dirname(__file__),"..","lambda", "textract_starter")),
            environment={
                "FORM_INPUT_BUCKET": form_input_bucket.bucket_name
            }
        )
        form_input_bucket.grant_read(textract_starter_lambda)

       # S3 event: trigger Lambda on object created (PUT)
        form_input_bucket.add_event_notification(
            s3.EventType.OBJECT_CREATED_PUT,
            s3_notifications.LambdaDestination(textract_starter_lambda),
        )
       # Allow Lambda to call Textract StartDocumentAnalysis API
        textract_starter_lambda.add_to_role_policy(
            iam.PolicyStatement(
                actions=["textract:StartDocumentAnalysis"],
                resources=["*"]
            )
        )

# ---------- DynamoDB tables (always-free tier friendly) ----------

        members_table = dynamodb.Table(
            self,
            "MembersTable",
            table_name="Members",
            partition_key=dynamodb.Attribute(
                name="member_number", type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.DESTROY,
        )
        groups_table = dynamodb.Table(
            self,
            "GroupsTable",
            table_name="Groups",
            partition_key=dynamodb.Attribute(
                name="group_code", type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.DESTROY,
        )
        plans_table = dynamodb.Table(
            self,
            "PlansTable",
            table_name="Plans",
            partition_key=dynamodb.Attribute(
                name="plan_code", type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.DESTROY,
        )

        benefits_table = dynamodb.Table(
            self,
            "BenefitsTable",
            table_name="Benefits",
            partition_key=dynamodb.Attribute(
                name="benefit_code", type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.DESTROY,
        )

        plan_benefits_table = dynamodb.Table(
            self,
            "PlanBenefitsTable",
            table_name="PlanBenefits",
            partition_key=dynamodb.Attribute(
                name="plan_code", type=dynamodb.AttributeType.STRING
            ),
            sort_key=dynamodb.Attribute(
                name="benefit_code", type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.DESTROY,
        )

        group_plans_table = dynamodb.Table(
            self,
            "GroupPlansTable",
            table_name="GroupPlans",
            partition_key=dynamodb.Attribute(
                name="group_code", type=dynamodb.AttributeType.STRING
            ),
            sort_key=dynamodb.Attribute(
                name="plan_code", type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.DESTROY,
        )

        member_plans_table = dynamodb.Table(
            self,
            "MemberPlansTable",
            table_name="MemberPlans",
            partition_key=dynamodb.Attribute(
                name="member_number", type=dynamodb.AttributeType.STRING
            ),
            sort_key=dynamodb.Attribute(
                name="plan_code", type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.DESTROY,
        )

        claims_table = dynamodb.Table(
            self,
            "ClaimsTable",
            table_name="Claims",
            partition_key=dynamodb.Attribute(
                name="claim_number", type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.DESTROY,
        )

        # Optional GSI for claims by member
        claims_table.add_global_secondary_index(
            index_name="ClaimsByMember",
            partition_key=dynamodb.Attribute(
                name="member_number", type=dynamodb.AttributeType.STRING
            ),
            sort_key=dynamodb.Attribute(
                name="date_of_service", type=dynamodb.AttributeType.STRING
            ),
        )
        # ---------- Seed data Lambda ----------

        seed_fn = lambda_.Function(
            self,
            "SeedDataFunction",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="seed_dynamodb.handler",
            code=lambda_.Code.from_asset(
                os.path.join(os.path.dirname(__file__), "..", "lambda", "seed_data")
            ),
            environment={
                "MEMBERS_TABLE": members_table.table_name,
                "GROUPS_TABLE": groups_table.table_name,
                "PLANS_TABLE": plans_table.table_name,
                "BENEFITS_TABLE": benefits_table.table_name,
                "PLAN_BENEFITS_TABLE": plan_benefits_table.table_name,
                "GROUP_PLANS_TABLE": group_plans_table.table_name,
                "MEMBER_PLANS_TABLE": member_plans_table.table_name,
                "CLAIMS_TABLE": claims_table.table_name,
            },
        )
    # Allow seed function to write to all tables
        for t in [
            members_table,
            groups_table,
            plans_table,
            benefits_table,
            plan_benefits_table,
            group_plans_table,
            member_plans_table,
            claims_table,
        ]:
            t.grant_read_write_data(seed_fn)
        # example resource
        # queue = sqs.Queue(
        #     self, "AwsFormIdpQueue",
        #     visibility_timeout=Duration.seconds(300),
        # )
