terraform {
  required_version = ">= 1.6.0"
}

resource "aws_db_subnet_group" "paypulse" {
  name       = "${var.project_name}-${var.environment}-db-subnets"
  subnet_ids = var.private_subnet_ids
}

resource "aws_db_instance" "postgres" {
  identifier             = "${var.project_name}-${var.environment}-pg"
  engine                 = "postgres"
  engine_version         = "16.4"
  instance_class         = var.instance_class
  allocated_storage      = var.allocated_storage_gb
  storage_encrypted      = true
  db_name                = var.db_name
  username               = var.db_admin_username
  password               = var.db_master_password
  db_subnet_group_name   = aws_db_subnet_group.paypulse.name
  vpc_security_group_ids = [var.database_security_group_id]
  publicly_accessible    = false
  skip_final_snapshot    = var.environment != "prod"

  tags = {
    Environment = var.environment
    ManagedBy   = "terraform"
  }
}
