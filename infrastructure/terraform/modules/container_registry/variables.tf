variable "project_name" {
  type = string
}

variable "environment" {
  type = string
}

variable "service_names" {
  type = list(string)
  default = [
    "frontend",
    "nginx-gateway",
    "payment-service",
    "telemetry-service",
    "ai-engine",
    "incident-service",
  ]
}
