# Story 7: Support Alibaba Cloud

Goal:

Handle all coding, configuration, optimization, and testing work required to
move the lab from the local minikube environment to Alibaba Cloud.

This story is not only about creating cloud infrastructure. It is the migration
hardening story for everything that already works locally: demo applications,
observability, incident injection, recovery scripts, access paths, resource
sizing, and verification workflows.

Acceptance criteria:

- The lab can be deployed on Alibaba Cloud with one command.
- The Alibaba Cloud deployment uses the same logical namespaces as local:
  `otel-demo` for applications and `observability` for the LGTM stack.
- The OpenTelemetry Demo deploys successfully on Alibaba Cloud and keeps using
  the external observability stack rather than re-enabling bundled Grafana,
  Prometheus, Jaeger, or OpenSearch.
- The observability stack deploys successfully on Alibaba Cloud and exposes a
  documented access path for Grafana.
- Metrics, logs, traces, dashboards, and alert rules work after the move to
  Alibaba Cloud.
- The incident injection scripts work against the Alibaba Cloud cluster with no
  local-minikube assumptions.
- Recovery scripts work against the Alibaba Cloud cluster for every supported
  incident where recovery is intentionally scripted.
- Cloud-specific values are separated from local values so local development
  remains stable.
- Cloud resource sizing is documented and tuned to avoid obvious waste while
  still keeping the demo reliable.
- A smoke-test workflow validates the Alibaba Cloud deployment end to end.
- A teardown workflow can remove the cloud deployment to control spend.

Implementation scope:

- Add or finish `infra` code for Alibaba Cloud ACK and the minimum supporting
  resources required by the demo.
- Add cloud-specific Helm values under the existing subprojects instead of
  overwriting local values.
- Add cloud orchestration commands that mirror the local lifecycle:
  provision, deploy, verify, access, and destroy.
- Update scripts so kube-context and namespace handling are explicit and safe
  for both local and cloud clusters.
- Validate image pull behavior from Alibaba Cloud, including any proxy,
  registry mirror, or pull-secret work needed by ACK.
- Review storage behavior for Loki, Tempo, Prometheus, PostgreSQL, and Valkey.
  Use ephemeral storage only when it is an intentional demo tradeoff.
- Review Service, Ingress, LoadBalancer, or port-forward access choices and
  document the selected path.
- Verify that alerting still works in Grafana without requiring a receiver.
- Verify that incident scripts create failures Kubernetes cannot automatically
  repair and that scripted recovery remains a separate operator action.

Out of scope:

- Production-grade high availability.
- Long-term data retention.
- Multi-region Alibaba Cloud deployment.
- Full cost optimization beyond PoC-scale right sizing.

Dependencies:

- Story 1 provides the base Alibaba Cloud Kubernetes cluster path.
- Stories 2, 3, and 4 provide the local application, observability, and incident
  behavior that must be preserved.

Open questions:

- Which ACK mode should be the default for demos: managed ACK, ACK Serverless,
  or another lower-cost option?
- Should Grafana be exposed through port-forward, Ingress, or LoadBalancer for
  the first cloud demo?
- Should Alibaba Cloud deployment use public upstream images, mirrored images,
  or an Alibaba Cloud Container Registry namespace?
