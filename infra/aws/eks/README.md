# AWS EKS Terraform

This provisions a cost-conscious EKS cluster for the Commandos demo stack.

Default region: `ap-south-1` (Asia Pacific, Mumbai).

Why `ap-south-1`:

- AWS official Price List data fetched on 2026-07-26 showed `ap-south-1` and
  `ap-south-2` tied as the cheapest eligible commercial EKS regions for this
  lab profile.
- Both had EKS control plane pricing at `$0.10/hour`, `t4g.small` Linux
  On-Demand at `$0.0112/hour`, and EBS `gp3` at `$0.0912/GB-month`.
- `ap-south-1` is selected as the default tie-breaker because it is the more
  established region. Override `aws_region` to use `ap-south-2`.

The approximate core monthly cost for the defaults is `$110.75/month`:

- 1 EKS control plane.
- 3 `t4g.small` managed worker nodes.
- 145 GiB of expected `gp3` storage, covering demo PVCs and node root volumes.

This estimate excludes NLB hourly/LCU charges, data transfer, CloudWatch logs,
snapshots, taxes, and any manually created resources.

## Cost Choices

- No NAT Gateway. Worker nodes run in public subnets to reach container
  registries directly.
- ARM `t4g.small` workers by default.
- `gp3` StorageClass for persistent volumes.
- AWS Load Balancer Controller is installed so the EKS deployment overlay can
  create an internet-facing NLB for `frontend-proxy`.

The default node group is ARM-based to minimize cost. If any image you deploy is
not multi-arch/ARM compatible, switch to x86 workers:

```hcl
node_instance_types = ["t3.small"]
node_ami_type       = "AL2023_x86_64_STANDARD"
```

To enable SSH on newly created managed worker nodes, provide an existing EC2 key
pair name and a source security group, typically a bastion or admin host security
group:

```hcl
node_ssh_key_name                  = "your-existing-ec2-key-pair-name"
node_ssh_source_security_group_ids = ["sg-0123456789abcdef0"]
```

Changing SSH remote access settings replaces the managed node group. Terraform
blocks `node_ssh_key_name` without a source security group unless
`allow_node_ssh_from_internet = true` is set explicitly.

## Usage

```sh
cd infra/aws/eks
terraform init
terraform plan
terraform apply
```

Configure `kubectl`:

```sh
aws eks update-kubeconfig --region ap-south-1 --name commandos-eks-demo
```

Then deploy the demo stack from the repository root:

```sh
make up eks
```

Destroy the demo stack before destroying the cluster:

```sh
make down eks
cd infra/aws/eks
terraform destroy
```

## Pricing Evidence

The region choice used AWS official Price List Bulk API files:

- `https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonEKS/current/region_index.json`
- `https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonEKS/current/ap-south-1/index.csv`
- `https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonEC2/current/ap-south-1/index.csv`

Re-run the comparison before long-lived use because cloud pricing changes.
