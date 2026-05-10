terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

resource "aws_dynamodb_table" "player_stats" {
  name         = "brawlstats-player-stats"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "userid"
  range_key    = "SK"

  attribute {
    name = "userid"
    type = "S"
  }

  attribute {
    name = "SK"
    type = "S"
  }
  attribute {
    name = "type"
    type = "S"
  }

  global_secondary_index {
    name            = "type-index"
    hash_key        = "type"
    projection_type = "ALL"
  }
}

# -----------------------------------------------
# IAM — role + policy for the Lambda
# -----------------------------------------------

resource "aws_iam_role" "get_and_update_stats" {
  name               = "brawlstats-get-and-update-stats"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

data "aws_iam_policy_document" "get_and_update_stats" {
  statement {
    actions   = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["arn:aws:logs:*:*:*"]
  }

  statement {
    actions = [
      "dynamodb:GetItem",
      "dynamodb:PutItem",
      "dynamodb:UpdateItem",
    ]
    resources = [aws_dynamodb_table.player_stats.arn]
  }

  statement {
    actions   = ["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:GetQueueAttributes"]
    resources = [aws_sqs_queue.active_users.arn]
  }
}

resource "aws_iam_role_policy" "get_and_update_stats" {
  name   = "brawlstats-get-and-update-stats"
  role   = aws_iam_role.get_and_update_stats.id
  policy = data.aws_iam_policy_document.get_and_update_stats.json
}

# -----------------------------------------------
# Lambda — get_and_update_stats
# -----------------------------------------------

data "archive_file" "get_and_update_stats" {
  type        = "zip"
  source_file = "${path.module}/../../lambdas/get_and_update_stats.py"
  output_path = "${path.module}/../../lambdas/zip/get_and_update_stats.zip"
}

resource "aws_lambda_function" "get_and_update_stats" {
  function_name    = "brawlstats-get_and_update_stats"
  filename         = data.archive_file.get_and_update_stats.output_path
  source_code_hash = data.archive_file.get_and_update_stats.output_base64sha256
  handler          = "get_and_update_stats.lambda_handler"
  runtime          = "python3.13"
  role             = aws_iam_role.get_and_update_stats.arn
  timeout          = 30

  environment {
    variables = {
      ACTIVE_USERS_TABLE     = aws_dynamodb_table.player_stats.name
      ACTIVE_USERS_QUEUE_URL = aws_sqs_queue.active_users.url
      BRAWLSTARS_API_KEY     = var.brawlstars_api_key
      BASE_URL               = var.api_base_url
    }
  }
}

resource "aws_lambda_event_source_mapping" "active_users_sqs" {
  event_source_arn = aws_sqs_queue.active_users.arn
  function_name    = aws_lambda_function.get_and_update_stats.arn
  batch_size       = 10
}
