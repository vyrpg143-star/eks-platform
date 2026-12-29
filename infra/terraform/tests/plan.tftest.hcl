# Runs with a pretend AWS provider, so it needs no account and costs nothing.
mock_provider "aws" {
  mock_data "aws_availability_zones" {
    defaults = { names = ["us-east-1a", "us-east-1b", "us-east-1c"] }
  }
  mock_data "aws_partition" {
    defaults = { partition = "aws" }
  }
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
}

variables {
  github_subject = "repo:owner@123/repo@456:ref:refs/heads/main"
}

run "private_and_limited" {
  command = plan

  assert {
    condition     = length(setintersection([for s in aws_subnet.public : s.cidr_block], [for s in aws_subnet.private : s.cidr_block])) == 0
    error_message = "Subnets overlap."
  }

  assert {
    condition     = aws_db_instance.main.publicly_accessible != true && aws_db_instance.main.storage_encrypted
    error_message = "The database must be private and encrypted."
  }

  assert {
    condition     = one(aws_eks_access_policy_association.deploy.access_scope).type == "namespace"
    error_message = "The pipeline must only have access to its namespace."
  }
}

run "wildcard_repository_is_rejected" {
  command = plan

  variables {
    github_subject = "repo:owner/*:ref:refs/heads/main"
  }

  expect_failures = [var.github_subject]
}

run "existing_github_provider_is_reused" {
  command = plan

  variables {
    create_github_provider = false
  }

  assert {
    condition     = length(aws_iam_openid_connect_provider.github) == 0
    error_message = "It must not create a second provider."
  }
}
