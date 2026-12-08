variable "project_name" {
  type = string
}

variable "environment" {
  type = string
}

variable "private_subnet_ids" {
  type = list(string)
}

variable "database_security_group_id" {
  type = string
}

variable "instance_class" {
  type    = string
  default = "db.t4g.micro"
}

variable "allocated_storage_gb" {
  type    = number
  default = 20
}

variable "db_name" {
  type    = string
  default = "paypulse"
}

variable "db_admin_username" {
  type    = string
  default = "paypulse_admin"
}

variable "db_master_password" {
  type      = string
  sensitive = true
}
