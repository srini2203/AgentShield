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
  name              = "/agentshield/${var.environment}/platform"
  retention_in_days = var.retention_days
  kms_key_id        = var.kms_key_arn

  tags = {
    Environment = var.environment
  }
}

output "log_group_name" {
  value = aws_cloudwatch_log_group.platform.name
}
