variable "project_name" {
  type    = string
  default = "paypulse-ai"
}

variable "environment" {
  type    = string
  default = "dev"
}

variable "aws_region" {
  type    = string
  default = "ap-south-1"
}

variable "vpc_cidr" {
  type    = string
  default = "10.20.0.0/16"
}

variable "availability_zones" {
  type    = list(string)
  default = ["ap-south-1a", "ap-south-1b"]
}

variable "db_master_password" {
  type        = string
  sensitive   = true
  description = "Provide via TF_VAR_db_master_password; never hardcode in git."
}
