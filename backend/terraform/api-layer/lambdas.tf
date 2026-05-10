# --- get_all_stats ---

data "archive_file" "get_all_stats" {
  type        = "zip"
  source_file = "${path.module}/../../lambdas/get_all_stats.py"
  output_path = "${path.module}/../../lambdas/zip/get_all_stats.zip"
}

resource "aws_lambda_function" "get_all_stats" {
  function_name    = "brawlstats-get-all-stats"
  filename         = data.archive_file.get_all_stats.output_path
  source_code_hash = data.archive_file.get_all_stats.output_base64sha256
  handler          = "get_all_stats.lambda_handler"
  runtime          = "python3.13"
  role             = aws_iam_role.get_all_stats.arn

  environment {
    variables = {
      PLAYER_STATS_TABLE = data.terraform_remote_state.data_layer.outputs.player_stats_table_name
    }
  }
}

resource "aws_apigatewayv2_integration" "get_all_stats" {
  api_id           = aws_apigatewayv2_api.main.id
  integration_type = "AWS_PROXY"
  integration_uri  = aws_lambda_function.get_all_stats.invoke_arn
}

resource "aws_apigatewayv2_route" "get_all_stats" {
  api_id    = aws_apigatewayv2_api.main.id
  route_key = "GET /stats"
  target    = "integrations/${aws_apigatewayv2_integration.get_all_stats.id}"
}

resource "aws_lambda_permission" "get_all_stats" {
  statement_id  = "AllowAPIGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.get_all_stats.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.main.execution_arn}/*/*"
}

# --- get_player_stats ---

data "archive_file" "get_player_stats" {
  type        = "zip"
  source_file = "${path.module}/../../lambdas/get_player_stats.py"
  output_path = "${path.module}/../../lambdas/zip/get_player_stats.zip"
}

resource "aws_lambda_function" "get_player_stats" {
  function_name    = "brawlstats-get-player-stats"
  filename         = data.archive_file.get_player_stats.output_path
  source_code_hash = data.archive_file.get_player_stats.output_base64sha256
  handler          = "get_player_stats.lambda_handler"
  runtime          = "python3.13"
  role             = aws_iam_role.get_player_stats.arn

  environment {
    variables = {
      PLAYER_STATS_TABLE = data.terraform_remote_state.data_layer.outputs.player_stats_table_name
    }
  }
}

resource "aws_apigatewayv2_integration" "get_player_stats" {
  api_id           = aws_apigatewayv2_api.main.id
  integration_type = "AWS_PROXY"
  integration_uri  = aws_lambda_function.get_player_stats.invoke_arn
}

resource "aws_apigatewayv2_route" "get_player_stats" {
  api_id    = aws_apigatewayv2_api.main.id
  route_key = "GET /stats/{userid}"
  target    = "integrations/${aws_apigatewayv2_integration.get_player_stats.id}"
}

resource "aws_lambda_permission" "get_player_stats" {
  statement_id  = "AllowAPIGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.get_player_stats.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.main.execution_arn}/*/*"
}
