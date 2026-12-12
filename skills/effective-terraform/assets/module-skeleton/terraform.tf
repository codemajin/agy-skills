# Reusable modules declare only lower-bound constraints for Terraform and providers.
# Place `provider` and `backend` blocks in the root module (not in this file).
terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 6.0"
    }
  }
}
