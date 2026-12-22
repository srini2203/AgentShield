output "vpc_id" {
  description = "Platform VPC ID"
  value       = module.network.vpc_id
}

output "database_endpoint" {
  description = "PostgreSQL RDS endpoint"
  value       = module.database.db_endpoint
}

output "secrets_manager_arn" {
  description = "Secrets Manager secret ARN for platform credentials"
  value       = module.secrets.secret_arn
}

output "log_group_name" {
  description = "CloudWatch log group for platform telemetry"
  value       = module.monitoring.log_group_name
}
