# Deployment & Infrastructure (`infra/terraform/` & `docker-compose.yml`)

## Containerized Stack (`docker-compose.yml`)
- `postgres` (`pgvector/pgvector:pg16`) with persistent `pgdata` volume and healthcheck
- `gateway` (FastAPI + LiteLLM on port `8001`)
- `api` (AgentShield FastAPI on port `8000`)
- `dashboard` (Streamlit SOC + Platform UI on port `8501`)
- `prometheus` (`9090`) & `grafana` (`3000`)
- `ollama` (`profiles: ["ollama"]`, optional local inference on `11434`)

## Terraform (`infra/terraform/`)
Modular AWS definitions (`network`, `database`, `secrets`, `monitoring`) using cost-conscious defaults (`db.t4g.micro`, KMS-encrypted RDS PostgreSQL in private subnets, Secrets Manager for credentials, CloudWatch log retention). Validated in CI via `terraform fmt -check`, `terraform validate`, `tflint`, and `checkov`.
