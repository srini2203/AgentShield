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

resource "aws_kms_key" "platform" {
  description             = "KMS key for ${var.project_name}-${var.environment} secrets and logs"
  deletion_window_in_days = 7
  enable_key_rotation     = true

  tags = {
    Environment = var.environment
  }
}

resource "aws_secretsmanager_secret" "platform_credentials" {
  name       = "${var.project_name}/${var.environment}/platform-credentials"
  kms_key_id = aws_kms_key.platform.arn

  tags = {
    Environment = var.environment
  }
}

output "kms_key_arn" {
  value = aws_kms_key.platform.arn
}

output "secret_arn" {
  value = aws_secretsmanager_secret.platform_credentials.arn
}
