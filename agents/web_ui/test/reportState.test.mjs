import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import ts from "typescript";

const source = readFileSync(new URL("../src/reportState.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.ES2020,
    target: ts.ScriptTarget.ES2020,
  },
});
const { keepLoadedReportForRecord } = await import(
  `data:text/javascript;base64,${Buffer.from(outputText).toString("base64")}`
);

test("keeps loaded post-mortem markdown across refreshes of the same report", () => {
  const current = {
    incidentId: "incident-1",
    path: "incident-1-postmortem.md",
    markdown: "# Rendered post-mortem",
  };
  const refreshedRecord = {
    id: "incident-1",
    metadata: { post_incident_report: "incident-1-postmortem.md" },
  };

  assert.equal(keepLoadedReportForRecord(current, refreshedRecord), current);
});

test("clears loaded post-mortem markdown when the selected record changes", () => {
  const current = {
    incidentId: "incident-1",
    path: "incident-1-postmortem.md",
    markdown: "# Rendered post-mortem",
  };
  const nextRecord = {
    id: "incident-2",
    metadata: { post_incident_report: "incident-2-postmortem.md" },
  };

  assert.equal(keepLoadedReportForRecord(current, nextRecord), null);
});

test("clears loaded post-mortem markdown when the report path changes", () => {
  const current = {
    incidentId: "incident-1",
    path: "incident-1-postmortem.md",
    markdown: "# Rendered post-mortem",
  };
  const regeneratedRecord = {
    id: "incident-1",
    metadata: { post_incident_report: "incident-1-postmortem-v2.md" },
  };

  assert.equal(keepLoadedReportForRecord(current, regeneratedRecord), null);
});
