output "vpc_id" {
  value = module.networking.vpc_id
}

output "eks_cluster_name" {
  value = module.container_hosting.cluster_name
}

output "rds_endpoint" {
  value = module.database.db_endpoint
}

output "ecr_repositories" {
  value = module.container_registry.repository_urls
}

output "monitoring_log_group" {
  value = module.monitoring.log_group_name
}
