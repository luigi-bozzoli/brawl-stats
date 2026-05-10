terraform {
  backend "s3" {
    bucket = "brawlstats-terraform-state"
    key    = "api-layer/terraform.tfstate"
    region = var.aws_region
  }
}
