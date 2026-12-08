output "cluster_name" {
  value = aws_eks_cluster.paypulse.name
}

output "cluster_endpoint" {
  value = aws_eks_cluster.paypulse.endpoint
}
