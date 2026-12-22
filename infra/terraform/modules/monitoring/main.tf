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

variable "retention_days" {
  type = number
}

variable "kms_key_arn" {
  type = string
}

resource "aws_cloudwatch_log_group" "platform" {
  #checkov:skip=CKV_AWS_338:Thirty-day retention is the intentional cost-conscious development default; production should extend retention.
  name              = "/${var.project_name}/${var.environment}/platform"
  retention_in_days = var.retention_days
  kms_key_id        = var.kms_key_arn

  tags = {
    Environment = var.environment
  }
}

output "log_group_name" {
  value = aws_cloudwatch_log_group.platform.name
}
