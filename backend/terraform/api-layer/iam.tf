data "aws_iam_policy_document" "lambda_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

# --- get_all_stats ---

resource "aws_iam_role" "get_all_stats" {
  name               = "brawlstats-get-all-stats"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

data "aws_iam_policy_document" "get_all_stats" {
  statement {
    actions   = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["arn:aws:logs:*:*:*"]
  }

  statement {
    actions = ["dynamodb:Query"]
    resources = [
      data.terraform_remote_state.data_layer.outputs.player_stats_table_arn,
      "${data.terraform_remote_state.data_layer.outputs.player_stats_table_arn}/index/type-index"
    ]
  }
}

resource "aws_iam_role_policy" "get_all_stats" {
  name   = "brawlstats-get-all-stats"
  role   = aws_iam_role.get_all_stats.id
  policy = data.aws_iam_policy_document.get_all_stats.json
}

# --- get_player_stats ---

resource "aws_iam_role" "get_player_stats" {
  name               = "brawlstats-get-player-stats"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

data "aws_iam_policy_document" "get_player_stats" {
  statement {
    actions   = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["arn:aws:logs:*:*:*"]
  }

  statement {
    actions   = ["dynamodb:Query"]
    resources = [data.terraform_remote_state.data_layer.outputs.player_stats_table_arn]
  }
}

resource "aws_iam_role_policy" "get_player_stats" {
  name   = "brawlstats-get-player-stats"
  role   = aws_iam_role.get_player_stats.id
  policy = data.aws_iam_policy_document.get_player_stats.json
}
