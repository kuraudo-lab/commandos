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
const { incidentIdFromReportPath, incidentIdFromRunbookPath, pathForRoute, routeFromLocation } = await import(
  `data:text/javascript;base64,${Buffer.from(outputText).toString("base64")}`
);

test("parses incident detail routes", () => {
  assert.deepEqual(routeFromLocation("/incidents/incident-1/runbook", "?status=all"), {
    resource: "incidents",
    filter: "all",
    selectedId: "incident-1",
    selectedReportPath: null,
    selectedRunbookPath: null,
    tab: "runbook",
    viewMode: "internal",
  });
});

test("uses all filter for direct resource links without a status query", () => {
  assert.equal(routeFromLocation("/incidents/incident-1", "").filter, "all");
  assert.equal(routeFromLocation("/reports/incident-1-postmortem.md", "").filter, "all");
  assert.equal(routeFromLocation("/runbooks/incident-1-runbook.md", "").filter, "all");
  assert.equal(routeFromLocation("/incidents", "").filter, "all");
});

test("parses top-level report routes and derives the source incident", () => {
  assert.deepEqual(routeFromLocation("/reports/incident-1-postmortem.md", ""), {
    resource: "reports",
    filter: "all",
    selectedId: "incident-1",
    selectedReportPath: "incident-1-postmortem.md",
    selectedRunbookPath: null,
    tab: "postmortem",
    viewMode: "internal",
  });
  assert.deepEqual(routeFromLocation("/reports", ""), {
    resource: "reports",
    filter: "all",
    selectedId: null,
    selectedReportPath: null,
    selectedRunbookPath: null,
    tab: "postmortem",
    viewMode: "internal",
  });
});

test("parses top-level runbook routes and derives the source incident", () => {
  assert.deepEqual(routeFromLocation("/runbooks/incident-1-runbook.md", ""), {
    resource: "runbooks",
    filter: "all",
    selectedId: "incident-1",
    selectedReportPath: null,
    selectedRunbookPath: "incident-1-runbook.md",
    tab: "runbook",
    viewMode: "internal",
  });
  assert.deepEqual(routeFromLocation("/runbooks", ""), {
    resource: "runbooks",
    filter: "all",
    selectedId: null,
    selectedReportPath: null,
    selectedRunbookPath: null,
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
      selectedReportPath: null,
      selectedRunbookPath: null,
      tab: "postmortem",
      viewMode: "internal",
    }),
    "/incidents/incident-1/postmortem?status=closed",
  );
  assert.equal(
    pathForRoute({
      resource: "reports",
      filter: "all",
      selectedId: "incident-1",
      selectedReportPath: "incident-1-postmortem.md",
      selectedRunbookPath: null,
      tab: "postmortem",
      viewMode: "internal",
    }),
    "/reports/incident-1-postmortem.md?status=all",
  );
  assert.equal(
    pathForRoute({
      resource: "runbooks",
      filter: "all",
      selectedId: "incident-1",
      selectedReportPath: null,
      selectedRunbookPath: "incident-1-runbook.md",
      tab: "runbook",
      viewMode: "internal",
    }),
    "/runbooks/incident-1-runbook.md?status=all",
  );
});

test("derives incident ids only from generated runbook paths", () => {
  assert.equal(incidentIdFromReportPath("incident-1-postmortem.md"), "incident-1");
  assert.equal(incidentIdFromReportPath("manual.md"), null);
  assert.equal(incidentIdFromRunbookPath("incident-1-runbook.md"), "incident-1");
  assert.equal(incidentIdFromRunbookPath("incident-1-runbook.pending.md"), "incident-1");
  assert.equal(incidentIdFromRunbookPath("manual.md"), null);
});
