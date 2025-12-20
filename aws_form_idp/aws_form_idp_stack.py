from aws_cdk import (
    # Duration,
    Stack,
    aws_s3 as s3,
    aws_lambda as lambda_,
    aws_s3_notifications as s3_notifications,
    aws_iam as iam,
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

        # example resource
        # queue = sqs.Queue(
        #     self, "AwsFormIdpQueue",
        #     visibility_timeout=Duration.seconds(300),
        # )
