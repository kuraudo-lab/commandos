# Runbook: frontend-service-selector-invalid

Symptoms:

- `service/frontend-proxy` exists in `otel-demo`.
- The Service has no endpoints.
- The demo app cannot be accessed through the frontend proxy.

Likely cause:

- The Service selector was patched to a value that does not match the
  `frontend-proxy` Pods.

Investigation:

```sh
kubectl get service frontend-proxy --namespace otel-demo -o yaml
kubectl get endpoints frontend-proxy --namespace otel-demo
kubectl get pods --namespace otel-demo -l opentelemetry.io/name=frontend-proxy
```

Recovery:

```sh
chaos/recover-incidents.sh recover frontend-service-selector-invalid
```

Verification:

```sh
chaos/recover-incidents.sh status frontend-service-selector-invalid
```
