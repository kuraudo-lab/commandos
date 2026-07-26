# Commandos: Agentic Incident Management

[English README](README.md)

这是一个用于在 Kubernetes 上演示 agentic incident management 的可复现实验环境。

当前支持本地 minikube 演示。阿里云部署暂未支持；相关 `ENV=cloud` 工作流仍是后续故事的占位实现。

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
