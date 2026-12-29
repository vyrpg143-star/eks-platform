variable "region" {
  type    = string
  default = "us-east-1"
}

variable "name" {
  description = "Name of the cluster, and prefix for everything else."
  type        = string
  default     = "eks-platform"
}

variable "github_subject" {
  description = "Which GitHub repository and branch may deploy. The README shows how to get it."
  type        = string

  validation {
    condition     = can(regex("^repo:[^*:/]+/[^*:/]+:ref:refs/heads/[^*]+$", var.github_subject))
    error_message = "Use repo:OWNER/REPO:ref:refs/heads/main or the format with @ID numbers, without wildcards."
  }
}

variable "create_github_provider" {
  description = "Set to false if the AWS account already has GitHub as an identity provider."
  type        = bool
  default     = true
}

variable "kubernetes_version" {
  type    = string
  default = "1.36"
}

variable "node_type" {
  type    = string
  default = "t3.small"
}

variable "vpc_cidr" {
  description = "If you change this, also change k8s/overlays/eks/networkpolicy.yaml."
  type        = string
  default     = "10.0.0.0/16"
}

variable "api_allowed_cidrs" {
  description = "Addresses that can reach the Kubernetes API. GitHub's hosted runners need the default. Login is always required."
  type        = list(string)
  default     = ["0.0.0.0/0"]
}
