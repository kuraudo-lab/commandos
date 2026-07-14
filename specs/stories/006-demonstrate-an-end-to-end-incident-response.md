# Story 6: Demonstrate an end-to-end incident response

Goal:

Create a repeatable demo that proves the lab works from setup through incident
resolution.

Acceptance criteria:

- A fresh checkout can run the documented setup path.
- The demo deploys the cluster, applications, observability stack, chaos tooling,
  and agents.
- A named incident scenario can be injected.
- The observability stack shows the incident.
- The agents detect the incident, coordinate response, perform a mitigation, and
  produce status updates.
- The environment can be torn down after the demo.

Implementation notes:

- This story should reuse the earlier stories rather than add new components.
- Capture the expected demo script as documentation.
- Keep the first demo short and reliable.

Out of scope:

- Polished product UI.
- Multiple incident scenarios in the first end-to-end demo.
