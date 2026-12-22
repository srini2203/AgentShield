terraform {
  required_version = ">= 1.6.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

module "network" {
  source        = "./modules/network"
  project_name  = var.project_name
  environment   = var.environment
  vpc_cidr      = var.vpc_cidr
  kms_key_arn   = module.secrets.kms_key_arn
}

module "secrets" {
  source       = "./modules/secrets"
  project_name = var.project_name
  environment  = var.environment
}

module "database" {
  source             = "./modules/database"
  project_name       = var.project_name
  environment        = var.environment
  vpc_id             = module.network.vpc_id
  private_subnet_ids = module.network.private_subnet_ids
  db_instance_class  = var.db_instance_class
  allocated_storage  = var.db_allocated_storage
  master_username    = var.db_username
  kms_key_arn        = module.secrets.kms_key_arn
}

module "monitoring" {
  source         = "./modules/monitoring"
  project_name   = var.project_name
  environment    = var.environment
  retention_days = var.log_retention_days
  kms_key_arn    = module.secrets.kms_key_arn
}
