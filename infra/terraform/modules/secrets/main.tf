terraform {
  required_version = ">= 1.6.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.0, < 6.0"
    }
  }
}

variable "project_name" {
  type = string
}

variable "environment" {
  type = string
}

data "aws_caller_identity" "current" {}

resource "aws_kms_key" "platform" {
  description             = "KMS key for ${var.project_name}-${var.environment} secrets and logs"
  deletion_window_in_days = 7
  enable_key_rotation     = true

  tags = {
    Environment = var.environment
  }
}

resource "aws_kms_key_policy" "platform" {
  key_id = aws_kms_key.platform.key_id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "EnableAccountIAMDelegation"
      Effect    = "Allow"
      Principal = { AWS = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:root" }
      Action    = "kms:*"
      Resource  = "*"
    }]
  })
}

output "kms_key_arn" {
  value = aws_kms_key.platform.arn
}
