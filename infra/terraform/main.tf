# Production for Moje nájemné: one server in Frankfurt that runs the whole Docker Compose stack.
# Overview and procedures: infra/README.md.

terraform {
  required_version = ">= 1.10"
  required_providers {
    aws    = { source = "hashicorp/aws", version = "~> 6.0" }
    random = { source = "hashicorp/random", version = "~> 3.6" }
  }
  # The state bucket is created once by infra/bootstrap-state.sh.
  backend "s3" {
    bucket       = "mojenajemne-tfstate-993298895423"
    key          = "prod/terraform.tfstate"
    region       = "eu-central-1"
    profile      = "veracity-serverless"
    encrypt      = true
    use_lockfile = true
  }
}

provider "aws" {
  region              = var.region
  profile             = var.aws_profile
  allowed_account_ids = [var.account_id]
  default_tags {
    tags = { Project = "mojenajemne", Environment = "prod", ManagedBy = "terraform" }
  }
}

locals {
  name   = "mojenajemne"
  params = "/mojenajemne/prod"
}

data "aws_caller_identity" "current" {}
