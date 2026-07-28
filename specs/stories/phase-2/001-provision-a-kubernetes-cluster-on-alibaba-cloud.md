# Story 1: Provision a Kubernetes cluster on Alibaba Cloud

Goal:

Provision a cost-conscious Kubernetes cluster on Alibaba Cloud with Terraform.

Acceptance criteria:

- Terraform creates the required Alibaba Cloud resources for a Kubernetes lab
  cluster.
- The cluster can be recreated from a clean checkout.
- Terraform outputs the information needed to access the cluster, including
  kubeconfig retrieval instructions or automation.
- The infrastructure is idempotent and can be applied repeatedly without
  unexpected replacement.
- The destroy path removes billable resources used by the lab.

Implementation notes:

- Prefer ACK Basic unless the project later needs ACK Pro features.
- Keep node count and instance types configurable.
- Make region, cluster name, and environment name configurable.
- Track billable resources explicitly, especially ECS nodes, cloud disks, load
  balancers, NAT gateways, EIPs, and log/monitoring services.

Out of scope:

- Multi-region or high-availability production architecture.
- Long-lived production data storage.
