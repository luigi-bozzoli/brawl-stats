import json
import os
import boto3

# =========================
# CONFIG
# =========================

DYNAMODB_TABLE = os.environ["ACTIVE_USERS_TABLE"]
SQS_QUEUE_URL  = os.environ["ACTIVE_USERS_QUEUE_URL"]

dynamodb = boto3.resource("dynamodb")
sqs      = boto3.client("sqs")

table = dynamodb.Table(DYNAMODB_TABLE)


# =========================
# HELPERS
# =========================

def get_active_user_ids() -> list[str]:
    """Scan the table and return all user IDs where inactive != true."""
    response = table.scan(
        FilterExpression="inactive <> :val",
        ExpressionAttributeValues={":val": True},
        ProjectionExpression="userid",
    )
    return [item["userid"] for item in response.get("Items", [])]


def send_to_sqs(user_id: str) -> None:
    sqs.send_message(
        QueueUrl=SQS_QUEUE_URL,
        MessageBody=json.dumps({"userid": user_id}),
    )


# =========================
# LAMBDA ENTRYPOINT
# =========================

def lambda_handler(event=None, context=None):
    user_ids = get_active_user_ids()
    print(f"Found {len(user_ids)} active user(s): {user_ids}")

    for user_id in user_ids:
        send_to_sqs(user_id)
        print(f"Sent message for user: {user_id}")

    return {"statusCode": 200, "dispatched": len(user_ids)}