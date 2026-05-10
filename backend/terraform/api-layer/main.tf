provider "aws" {
  region = var.aws_region
}

data "terraform_remote_state" "data_layer" {
  backend = "s3"
  config = {
    bucket = "brawlstats-terraform-state"
    key    = "data-layer/terraform.tfstate"
    region = var.aws_region
  }
}

resource "aws_apigatewayv2_api" "main" {
  name          = "brawlstats-api"
  protocol_type = "HTTP"

  cors_configuration {
    allow_origins = ["*"]
    allow_methods = ["GET"]
    allow_headers = ["Content-Type"]
  }
}

resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.main.id
  name        = "$default"
  auto_deploy = true

  default_route_settings {
    throttling_rate_limit  = 50
    throttling_burst_limit = 100
  }
}
