import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import ts from "typescript";

const source = readFileSync(new URL("../src/routes.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.ES2020,
    target: ts.ScriptTarget.ES2020,
  },
});
const { incidentIdFromRunbookPath, pathForRoute, routeFromLocation } = await import(
  `data:text/javascript;base64,${Buffer.from(outputText).toString("base64")}`
);

test("parses incident detail routes", () => {
  assert.deepEqual(routeFromLocation("/incidents/incident-1/runbook", "?status=all"), {
    resource: "incidents",
    filter: "all",
    selectedId: "incident-1",
    selectedRunbookPath: null,
    tab: "runbook",
    viewMode: "internal",
  });
});

test("parses top-level runbook routes and derives the source incident", () => {
  assert.deepEqual(routeFromLocation("/runbooks/incident-1-runbook.md", ""), {
    resource: "runbooks",
    filter: "active",
    selectedId: "incident-1",
    selectedRunbookPath: "incident-1-runbook.md",
    tab: "runbook",
    viewMode: "internal",
  });
});

test("builds resty incident and runbook paths", () => {
  assert.equal(
    pathForRoute({
      resource: "incidents",
      filter: "closed",
      selectedId: "incident-1",
      selectedRunbookPath: null,
      tab: "postmortem",
      viewMode: "internal",
    }),
    "/incidents/incident-1/postmortem?status=closed",
  );
  assert.equal(
    pathForRoute({
      resource: "runbooks",
      filter: "all",
      selectedId: "incident-1",
      selectedRunbookPath: "incident-1-runbook.md",
      tab: "runbook",
      viewMode: "internal",
    }),
    "/runbooks/incident-1-runbook.md?status=all",
  );
});

test("derives incident ids only from generated runbook paths", () => {
  assert.equal(incidentIdFromRunbookPath("incident-1-runbook.md"), "incident-1");
  assert.equal(incidentIdFromRunbookPath("incident-1-runbook.pending.md"), "incident-1");
  assert.equal(incidentIdFromRunbookPath("manual.md"), null);
});
