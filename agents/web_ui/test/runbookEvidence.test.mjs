import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import ts from "typescript";

const source = readFileSync(new URL("../src/runbookEvidence.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.ES2020,
    target: ts.ScriptTarget.ES2020,
  },
});
const { loadedRunbooksFromEvidence } = await import(
  `data:text/javascript;base64,${Buffer.from(outputText).toString("base64")}`
);

test("loads approved runbook evidence from stable metadata", () => {
  const loaded = loadedRunbooksFromEvidence([
    {
      Type: "runbook",
      Reference: "source-runbook.md",
      Summary:
        'runbook-context-loaded:source-runbook.md: loaded approved runbook; metadata={"path":"source-runbook.md","reason":"matched incident type and affected service","source_incident_id":"source-incident","used_by_operations_lead":true}',
    },
    {
      Type: "runbook",
      Reference: "source-runbook.md",
      Summary:
        'runbook-context-loaded:source-runbook.md: duplicate; metadata={"path":"source-runbook.md","reason":"matched incident type and affected service","source_incident_id":"source-incident"}',
    },
  ]);

  assert.deepEqual(loaded, [
    {
      path: "source-runbook.md",
      sourceIncidentId: "source-incident",
      reason: "matched incident type and affected service",
      summary:
        'runbook-context-loaded:source-runbook.md: loaded approved runbook; metadata={"path":"source-runbook.md","reason":"matched incident type and affected service","source_incident_id":"source-incident","used_by_operations_lead":true}',
    },
  ]);
});
