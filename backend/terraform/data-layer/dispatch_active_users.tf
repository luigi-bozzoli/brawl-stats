# -----------------------------------------------
# DynamoDB — active users table
# -----------------------------------------------

resource "aws_dynamodb_table" "active_users" {
  name         = "brawlstats-active-users"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "userid"

  attribute {
    name = "userid"
    type = "S"
  }
}

resource "aws_dynamodb_table_item" "test_user" {
  table_name = aws_dynamodb_table.active_users.name
  hash_key   = aws_dynamodb_table.active_users.hash_key

  item = jsonencode({
    userid   = { S = "#8J9J8PQ8G" }
    inactive = { BOOL = false }
  })
}

# -----------------------------------------------
# SQS — queue that receives one message per user
# -----------------------------------------------

resource "aws_sqs_queue" "active_users" {
  name = "brawlstats-active-users"
}

# -----------------------------------------------
# IAM — role + policy for the Lambda
# -----------------------------------------------

resource "aws_iam_role" "dispatch_active_users" {
  name               = "brawlstats-dispatch-active-users"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

data "aws_iam_policy_document" "dispatch_active_users" {
  statement {
    actions   = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["arn:aws:logs:*:*:*"]
  }

  statement {
    actions   = ["dynamodb:Scan"]
    resources = [aws_dynamodb_table.active_users.arn]
  }

  statement {
    actions   = ["sqs:SendMessage"]
    resources = [aws_sqs_queue.active_users.arn]
  }
}

resource "aws_iam_role_policy" "dispatch_active_users" {
  name   = "brawlstats-dispatch-active-users"
  role   = aws_iam_role.dispatch_active_users.id
  policy = data.aws_iam_policy_document.dispatch_active_users.json
}

# -----------------------------------------------
# Lambda — dispatch_active_users
# -----------------------------------------------

data "archive_file" "dispatch_active_users" {
  type        = "zip"
  source_file = "${path.module}/../../lambdas/dispatch_active_users.py"
  output_path = "${path.module}/../../lambdas/zip/dispatch_active_users.zip"
}

resource "aws_lambda_function" "dispatch_active_users" {
  function_name    = "brawlstats-dispatch-active-users"
  filename         = data.archive_file.dispatch_active_users.output_path
  source_code_hash = data.archive_file.dispatch_active_users.output_base64sha256
  handler          = "dispatch_active_users.lambda_handler"
  runtime          = "python3.13"
  role             = aws_iam_role.dispatch_active_users.arn
  timeout          = 30

  environment {
    variables = {
      ACTIVE_USERS_TABLE     = aws_dynamodb_table.active_users.name
      ACTIVE_USERS_QUEUE_URL = aws_sqs_queue.active_users.url
    }
  }
}

# -----------------------------------------------
# EventBridge — trigger every hour
# -----------------------------------------------

resource "aws_cloudwatch_event_rule" "dispatch_active_users_hourly" {
  name                = "brawlstats-dispatch-active-users-hourly"
  schedule_expression = "cron(0 8-23 * * ? *)"
}

resource "aws_cloudwatch_event_target" "dispatch_active_users" {
  rule      = aws_cloudwatch_event_rule.dispatch_active_users_hourly.name
  target_id = "dispatch_active_users"
  arn       = aws_lambda_function.dispatch_active_users.arn
}

resource "aws_lambda_permission" "allow_eventbridge" {
  statement_id  = "AllowEventBridgeInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.dispatch_active_users.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.dispatch_active_users_hourly.arn
}
