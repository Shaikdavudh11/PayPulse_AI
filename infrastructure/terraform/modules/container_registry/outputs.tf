output "repository_urls" {
  description = "ECR mirror URLs alongside primary GHCR registry (ghcr.io)"
  value       = { for k, v in aws_ecr_repository.services : k => v.repository_url }
}
