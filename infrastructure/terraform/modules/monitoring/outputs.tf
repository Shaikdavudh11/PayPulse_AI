output "log_group_name" {
  value = aws_cloudwatch_log_group.paypulse.name
}

output "alerts_topic_arn" {
  value = aws_sns_topic.sre_alerts.arn
}
