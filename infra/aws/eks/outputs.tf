output "aws_region" {
  description = "AWS region used for the cluster."
  value       = var.aws_region
}

output "cluster_name" {
  description = "EKS cluster name."
  value       = aws_eks_cluster.this.name
}

output "cluster_endpoint" {
  description = "EKS API endpoint."
  value       = aws_eks_cluster.this.endpoint
}

output "vpc_id" {
  description = "VPC ID."
  value       = aws_vpc.this.id
}

output "public_subnet_ids" {
  description = "Public subnet IDs used by EKS and internet-facing load balancers."
  value       = aws_subnet.public[*].id
}

output "node_role_arn" {
  description = "IAM role ARN used by managed worker nodes."
  value       = aws_iam_role.nodes.arn
}

output "kubeconfig_update_command" {
  description = "Command to configure kubectl for this cluster."
  value       = "aws eks update-kubeconfig --region ${var.aws_region} --name ${aws_eks_cluster.this.name}"
}

output "estimated_core_monthly_usd" {
  description = "Approximate core monthly cost from AWS official prices captured on 2026-07-26: EKS control plane + desired t4g.small workers + expected gp3 storage only. Excludes NLB LCU, data transfer, snapshots, CloudWatch, and taxes."
  value       = var.aws_region == "ap-south-1" && var.node_instance_types == ["t4g.small"] ? 110.75 : null
}
