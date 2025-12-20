# Create a minimal handler function
import json


def handler(event, context):
    print("Textract event starter lambda invoked", json.dumps(event))

    return {
        "statusCode": 200,
        "body": json.dumps({"message": "StartTextractFunction OK"})
    }