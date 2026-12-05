# Production for Moje nájemné: one server in Stockholm (eu-north-1, a region with no other workloads of the account) that runs the whole Docker Compose stack.
# Overview and procedures: infra/README.md.

terraform {
  required_version = ">= 1.10"
  required_providers {
    aws     = { source = "hashicorp/aws", version = "~> 6.0" }
    random  = { source = "hashicorp/random", version = "~> 3.6" }
    archive = { source = "hashicorp/archive", version = "~> 2.7" }
  }
  # The state bucket is created once by infra/bootstrap-state.sh.
  backend "s3" {
    bucket       = "mojenajemne-tfstate-eu-north-1-993298895423"
    key          = "prod/terraform.tfstate"
    region       = "eu-north-1"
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
