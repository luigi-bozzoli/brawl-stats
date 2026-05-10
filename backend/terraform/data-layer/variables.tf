variable "aws_region" {
  default = "eu-south-1"
}

variable "brawlstars_api_key" {
  type      = string
  sensitive = true
}

variable "api_base_url" {
  type        = string
  description = "Base URL for the Brawl Stars API"
  default     = "https://api.example.com"
}
