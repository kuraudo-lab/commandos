variable "aws_region" {
  description = "AWS region for the EKS lab. Defaults to us-east-1 as the stable fallback region after ap-south-1 deployment issues."
  type        = string
  default     = "us-east-1"
}

variable "environment" {
  description = "Environment label applied to resources."
  type        = string
  default     = "demo"
}

variable "cluster_name" {
  description = "EKS cluster name."
  type        = string
  default     = "commandos-eks-demo"
}

variable "cluster_version" {
  description = "Optional EKS Kubernetes version. Leave null to use the AWS default for new clusters."
  type        = string
  default     = null
}

variable "vpc_cidr" {
  description = "CIDR block for the lab VPC."
  type        = string
  default     = "10.42.0.0/16"
}

variable "public_subnet_count" {
  description = "Number of public subnets to create. Use at least 2 for EKS and load balancers."
  type        = number
  default     = 3

  validation {
    condition     = var.public_subnet_count >= 2
    error_message = "public_subnet_count must be at least 2."
  }
}

variable "node_instance_types" {
  description = "Managed node group instance types. t4g.small is the cheapest eligible Graviton shape found in official pricing for the default region."
  type        = list(string)
  default     = ["t4g.small"]
}

variable "node_ami_type" {
  description = "AMI type for the managed node group."
  type        = string
  default     = "AL2023_ARM_64_STANDARD"
}

variable "node_desired_size" {
  description = "Desired worker node count."
  type        = number
  default     = 3
}

variable "node_min_size" {
  description = "Minimum worker node count."
  type        = number
  default     = 2
}

variable "node_max_size" {
  description = "Maximum worker node count."
  type        = number
  default     = 4
}

variable "node_disk_size_gib" {
  description = "Root volume size per worker node."
  type        = number
  default     = 20
}

variable "node_ssh_key_name" {
  description = "Optional EC2 key pair name for SSH access to managed worker nodes. Changing this replaces the node group."
  type        = string
  default     = null
}

variable "node_ssh_source_security_group_ids" {
  description = "Security group IDs allowed to SSH to managed worker nodes when node_ssh_key_name is set."
  type        = set(string)
  default     = []
}

variable "allow_node_ssh_from_internet" {
  description = "Allow EKS to open SSH on worker nodes to 0.0.0.0/0 when node_ssh_key_name is set and no source security groups are provided."
  type        = bool
  default     = false
}

variable "create_gp3_storage_class" {
  description = "Create the gp3 StorageClass expected by the EKS Helm values."
  type        = bool
  default     = true
}

variable "enable_aws_load_balancer_controller" {
  description = "Install AWS Load Balancer Controller so Service type LoadBalancer annotations can provision NLBs."
  type        = bool
  default     = true
}

variable "aws_load_balancer_controller_app_version" {
  description = "AWS Load Balancer Controller app version used to fetch the matching IAM policy document."
  type        = string
  default     = "2.13.4"
}

variable "aws_load_balancer_controller_chart_version" {
  description = "AWS Load Balancer Controller Helm chart version."
  type        = string
  default     = "1.13.4"
}

variable "additional_tags" {
  description = "Additional tags to apply to AWS resources."
  type        = map(string)
  default     = {}
}
