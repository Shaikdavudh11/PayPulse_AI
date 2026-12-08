terraform {
  required_version = ">= 1.6.0"
}

resource "aws_cloudwatch_log_group" "paypulse" {
  name              = "/paypulse/${var.environment}/microservices"
  retention_in_days = var.log_retention_days

  tags = {
    Environment = var.environment
    ManagedBy   = "terraform"
  }
}

resource "aws_sns_topic" "sre_alerts" {
  name = "${var.project_name}-${var.environment}-sre-alerts"
}
