# Commandos: Agentic Incident Management

[English README](README.md)

这是一个用于在 Kubernetes 上演示 agentic incident management 的可复现实验环境。

当前默认支持本地 minikube 演示。阿里云部署暂未支持；同时仓库提供 AWS EKS 覆盖配置，可把同一套 demo stack 部署到已有 EKS 集群。

## 本地演示

如果网络需要本地代理，先导出代理变量：

```sh
export https_proxy=http://127.0.0.1:7897
export http_proxy=http://127.0.0.1:7897
export all_proxy=socks5://127.0.0.1:7897
```

构建或更新完整本地环境：

```sh
make up local MINIKUBE_HTTP_PROXY=http://host.minikube.internal:7897
```

这个命令会启动 `kuraudo-lab` minikube profile，部署 `observability` 命名空间，部署 OpenTelemetry Demo，并运行 smoke checks。

在单独终端转发 demo 应用和观测端点：

```sh
make ports-forward local
```

在另一个终端启动 incident record API 和 React UI：

```sh
make serve local
```

常用地址：

- Demo app: `http://localhost:8080/`
- Load Generator: `http://localhost:8080/loadgen/`
- Feature Flags: `http://localhost:8080/feature/`
- Grafana: `http://localhost:3000/`，账号密码 `admin` / `admin`
- Prometheus: `http://localhost:9090/`
- Mimir: `http://localhost:9009/`
- Incident record API: `http://localhost:8090/`
- Incident management UI: `http://localhost:8091/`

如果需要显式创建本地 demo incident records：

```sh
make seed local
```

验证已有本地环境：

```sh
make verify local
```

注入并恢复一个示例 incident：

```sh
chaos/incidents.sh inject frontend-service-selector-invalid
chaos/incidents.sh status frontend-service-selector-invalid
chaos/recover-incidents.sh recover frontend-service-selector-invalid
```

停止本地 minikube profile：

```sh
make down local
```

`make down local` 不会删除本地 incident 状态。

## AWS EKS 演示

用 Terraform 创建默认低成本 EKS 集群：

```sh
make eks-infra-init
make eks-infra-plan
make eks-infra-apply
```

Terraform 代码位于 `infra/aws/eks`。默认 region 是 `ap-south-1`，因为 2026-07-26 查询 AWS 官方 Price List 后，`ap-south-1` 和 `ap-south-2` 在本实验的核心成本上并列最低；默认选择更成熟的 `ap-south-1` 作为 tie-breaker。如需切换，可覆盖 Terraform 的 `aws_region`。

Terraform 创建的集群包含：

- 公有子网，不创建 NAT Gateway，以降低 PoC 成本。
- 默认使用 `t4g.small` 的 ARM managed node group。
- EBS CSI 和默认 `gp3` StorageClass。
- AWS Load Balancer Controller，用于创建 NLB-backed `Service`。

Terraform 完成后，用输出命令配置 `kubectl`：

```sh
cd infra/aws/eks
terraform output kubeconfig_update_command
```

EKS 部署流程假设当前 `kubectl` context 已经指向该集群，并且操作机已安装 Helm 和 `kubectl`。

部署到当前 EKS context：

```sh
make up eks
```

这个命令会复用本地 Helm values，并叠加 EKS 覆盖配置：

- `apps/opentelemetry-demo/values-eks.yaml` 通过 internet-facing AWS Network
  Load Balancer 暴露 `frontend-proxy`。
- `observability/*/values-eks.yaml` 为 Prometheus、Loki、Tempo、Grafana 启用
  `gp3` PVC。
- `observability/mimir/mimir-eks.yaml` 用 `gp3` PVC 替换 Mimir 的本地
  `emptyDir`。

查看公开 demo 入口：

```sh
kubectl get svc frontend-proxy -n otel-demo
```

Grafana 仍保持 `ClusterIP`，因为 demo 默认账号密码是 `admin` / `admin`。访问时使用端口转发：

```sh
kubectl port-forward -n observability svc/observability-grafana 3000:80
```

验证已有 EKS 部署：

```sh
make verify eks
```

移除已部署的 release，但不删除集群：

```sh
make down eks
```

移除 release 后删除 demo 命名空间：

```sh
make destroy eks
```

删除 demo stack 后，再删除 Terraform 管理的基础设施：

```sh
make eks-infra-destroy
```
