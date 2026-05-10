terraform {
  backend "s3" {
    bucket = "brawlstats-terraform-state"
    key    = "data-layer/terraform.tfstate"
    region = var.aws_region
  }
}

data "aws_iam_policy_document" "lambda_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

provider "aws" {
  region = var.aws_region
}
