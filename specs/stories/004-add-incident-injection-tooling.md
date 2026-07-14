# Story 4: Add incident injection tooling

Goal:

Provide repeatable ways to inject faults into the sample applications and
cluster so the incident response system can be tested.

Acceptance criteria:

- A developer can trigger named incident scenarios with one command.
- The first scenarios include service downtime, high latency, and resource
  exhaustion.
- Each scenario has a clear start, expected signal, and cleanup path.
- Incident injection works locally on minikube and in Alibaba Cloud where
  practical.
- The injected incident is visible through the observability stack.

Implementation notes:

- Evaluate existing chaos tools before writing custom tooling.
- Keep scenarios deterministic enough for demos and regression tests.
- Store scenario definitions as code under the `chaos` subproject.

Out of scope:

- Broad chaos engineering coverage.
- Destructive tests that risk persistent cloud resources or data.
