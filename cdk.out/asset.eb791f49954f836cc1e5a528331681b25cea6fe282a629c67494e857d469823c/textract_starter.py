# Create a minimal handler function
import json
import urllib.parse
import boto3

textract = boto3.client("textract")

def handler(event, context):
    print("Textract event starter lambda invoked", json.dumps(event))

    # S3 PUT event structure: records list of objects
    for record in event.get("Records", []):
        s3_info = record.get("s3", {})
        bucket_name = s3_info.get("bucket", {}).get("name")
        object_key = s3_info.get("object", {}).get("key")
         # URL-decode key (S3 can encode spaces etc.)   
        object_key = urllib.parse.unquote_plus(object_key)
        print(f"New object: {bucket_name}/{object_key}")

        # Start asynchronous Textract job for FORMS + TABLES
        
        response = textract.start_document_analysis(
            DocumentLocation={
                "S3Object": {
                    "Bucket": bucket_name,
                    "Name": object_key
                }
            },
            FeatureTypes=["FORMS", "TABLES"]
        )
        print(f"Started Textract job: {response['JobId']}")

    return {
        "statusCode": 200,
        "body": json.dumps({"message": "StartTextractFunction OK"})
    }