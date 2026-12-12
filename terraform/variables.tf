# Variables — NovaEnterprise Terraform deployment
# Phase 14 (P14-5)

variable "aws_region" {
  description = "AWS region for deployment"
  type        = string
  default     = "us-east-1"
}

variable "environment" {
  description = "Deployment environment (dev / staging / prod)"
  type        = string
  default     = "dev"
  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "environment must be dev, staging, or prod"
  }
}

variable "app_name" {
  description = "Application name used as a prefix for all resources"
  type        = string
  default     = "nova-enterprise"
}

variable "backend_cpu" {
  description = "ECS task CPU units for the backend service (1024 = 1 vCPU)"
  type        = number
  default     = 512
}

variable "backend_memory" {
  description = "ECS task memory in MiB for the backend service"
  type        = number
  default     = 1024
}

variable "frontend_cpu" {
  description = "ECS task CPU units for the frontend service"
  type        = number
  default     = 256
}

variable "frontend_memory" {
  description = "ECS task memory in MiB for the frontend service"
  type        = number
  default     = 512
}
