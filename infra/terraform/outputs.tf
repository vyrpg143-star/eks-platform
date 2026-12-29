output "platform_env" {
  description = "Contents of k8s/overlays/eks/platform.env. No passwords, only names and addresses."
  value       = <<-EOT
    AWS_REGION=${var.region}
    DB_HOST=${aws_db_instance.main.address}
    DB_NAME=${aws_db_instance.main.db_name}
    DB_SECRET_ARN=${aws_db_instance.main.master_user_secret[0].secret_arn}
    APP_ROLE_ARN=${aws_iam_role.app.arn}
  EOT
}

output "github_variables" {
  description = "Repository variables the deploy job needs."
  value = {
    AWS_REGION      = var.region
    AWS_DEPLOY_ROLE = aws_iam_role.deploy.arn
    ECR_REPOSITORY  = aws_ecr_repository.app.repository_url
    EKS_CLUSTER     = aws_eks_cluster.main.name
  }
}
