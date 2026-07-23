import React, { useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Check,
  CircleDot,
  Download,
  FileText,
  MessageSquare,
  RefreshCw,
  ShieldAlert,
  X,
} from "lucide-react";
import { commentsForAnchor, parseMarkdownBlocks } from "./markdown";
import { keepLoadedReportForRecord, type LoadedReport } from "./reportState";
import { loadedRunbooksFromEvidence } from "./runbookEvidence";
import {
  incidentIdFromReportPath,
  incidentIdFromRunbookPath,
  pathForRoute,
  routeFromLocation,
  type DetailTab,
  type UiRoute,
  type ViewMode,
} from "./routes";
import "./styles.css";

const AUTO_REFRESH_OPTIONS = [
  { label: "5s", value: 5_000 },
  { label: "10s", value: 10_000 },
  { label: "15s", value: 15_000 },
  { label: "30s", value: 30_000 },
  { label: "60s", value: 60_000 },
  { label: "5min", value: 300_000 },
  { label: "Never", value: 0 },
];

type IncidentSummary = {
  id: string;
  title: string;
  status: string;
  severity: string;
  affected_service: string;
  created_at: string;
  closed_at: string | null;
};

type IncidentRecord = {
  id: string;
  path: string;
  metadata: Record<string, any>;
  markdown: string;
};

type PostmortemReportSummary = {
  incident_id: string;
  title: string;
  report_path: string;
  created_at: string;
  closed_at: string | null;
};

type RunbookComment = {
  id: string;
  anchor: string;
  text: string;
  author: string;
  created_at: string;
};

type RunbookResponse = {
  incident_id: string;
  runbook_path: string;
  markdown: string;
  review_state: "candidate" | "approved" | "changes_requested";
  comments: RunbookComment[];
  pending_path: string | null;
  pending_markdown: string | null;
  diff_markdown: string | null;
  record: IncidentRecord;
};

type RunbookSummary = {
  incident_id: string;
  title: string;
  runbook_path: string;
  review_state: "candidate" | "approved" | "changes_requested";
  pending_path: string | null;
  created_at: string;
  generated_at: string;
};

type ParsedRecord = {
  timeline: Array<{ time: string; role: string; status: string; text: string }>;
  decisions: Array<Record<string, string>>;
  actions: Array<Record<string, string>>;
  approvals: Array<Record<string, string>>;
  evidence: Array<Record<string, string>>;
  communications: Array<Record<string, string>>;
};

const api = {
  async list(status: string): Promise<{ incidents: IncidentSummary[] }> {
    const response = await fetch(`/api/incidents?status=${status}`);
    if (!response.ok) throw new Error(`list failed: ${response.status}`);
    return response.json();
  },
  async get(id: string): Promise<IncidentRecord> {
    const response = await fetch(`/api/incidents/${id}`);
    if (!response.ok) throw new Error(`get failed: ${response.status}`);
    return response.json();
  },
  async post(path: string, body: unknown): Promise<any> {
    const response = await fetch(`/api${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!response.ok) throw new Error(`request failed: ${response.status}`);
    return response.json();
  },
  async patch(path: string, body: unknown): Promise<any> {
    const response = await fetch(`/api${path}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!response.ok) throw new Error(`request failed: ${response.status}`);
    return response.json();
  },
  async report(path: string): Promise<string> {
    const response = await fetch(`/api/reports/${path}`);
    if (!response.ok) throw new Error(`report failed: ${response.status}`);
    return response.text();
  },
  async reports(): Promise<{ reports: PostmortemReportSummary[] }> {
    const response = await fetch("/api/reports");
    if (!response.ok) throw new Error(`reports failed: ${response.status}`);
    return response.json();
  },
  async runbook(path: string): Promise<string> {
    const response = await fetch(`/api/runbooks/${path}`);
    if (!response.ok) throw new Error(`runbook failed: ${response.status}`);
    return response.text();
  },
  async runbooks(): Promise<{ runbooks: RunbookSummary[] }> {
    const response = await fetch("/api/runbooks");
    if (!response.ok) throw new Error(`runbooks failed: ${response.status}`);
    return response.json();
  },
  async generatePostmortem(id: string): Promise<{
    incident_id: string;
    report_path: string;
    markdown: string;
    record: IncidentRecord;
  }> {
    const response = await fetch(`/api/incidents/${id}/postmortem`, {
      method: "POST",
    });
    if (!response.ok) throw new Error(`generate report failed: ${response.status}`);
    return response.json();
  },
  async generateRunbook(id: string): Promise<RunbookResponse> {
    const response = await fetch(`/api/incidents/${id}/runbook`, {
      method: "POST",
    });
    if (!response.ok) throw new Error(`generate runbook failed: ${response.status}`);
    return response.json();
  },
  async getRunbookPayload(id: string): Promise<RunbookResponse> {
    const response = await fetch(`/api/incidents/${id}/runbook`);
    if (!response.ok) throw new Error(`runbook payload failed: ${response.status}`);
    return response.json();
  },
  async commentRunbook(
    id: string,
    body: { anchor: string; text: string; author: string; created_at: string },
  ): Promise<RunbookResponse> {
    return api.post(`/incidents/${id}/runbook/comments`, body);
  },
  async approveRunbook(id: string): Promise<RunbookResponse> {
    return api.post(`/incidents/${id}/runbook/approve`, {
      reviewed_at: now(),
      reviewer: "human_operator",
      notes: "Approved from local UI.",
    });
  },
  async requestRunbookChanges(id: string): Promise<RunbookResponse> {
    return api.post(`/incidents/${id}/runbook/request-changes`, {
      reviewed_at: now(),
      reviewer: "human_operator",
      notes: "Changes requested from local UI.",
    });
  },
};

async function loadRunbookFromRecord(record: IncidentRecord): Promise<RunbookResponse | null> {
  const info = record.metadata.generated_runbook;
  if (!info?.path) return null;
  return api.getRunbookPayload(record.id);
}

function App() {
  const [initialRoute] = useState(() => routeFromLocation(window.location.pathname, window.location.search));
  const [resource, setResource] = useState<UiRoute["resource"]>(initialRoute.resource);
  const [filter, setFilter] = useState(initialRoute.filter);
  const [incidents, setIncidents] = useState<IncidentSummary[]>([]);
  const [reports, setReports] = useState<PostmortemReportSummary[]>([]);
  const [runbooks, setRunbooks] = useState<RunbookSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(initialRoute.selectedId);
  const [selectedReportPath, setSelectedReportPath] = useState<string | null>(
    initialRoute.selectedReportPath,
  );
  const [selectedRunbookPath, setSelectedRunbookPath] = useState<string | null>(
    initialRoute.selectedRunbookPath,
  );
  const [record, setRecord] = useState<IncidentRecord | null>(null);
  const [report, setReport] = useState<LoadedReport | null>(null);
  const [runbook, setRunbook] = useState<RunbookResponse | null>(null);
  const [error, setError] = useState("");
  const [isManualOpen, setManualOpen] = useState(false);
  const [autoRefreshMs, setAutoRefreshMs] = useState(30_000);
  const [viewMode, setViewMode] = useState<ViewMode>(initialRoute.viewMode);
  const [activeTab, setActiveTab] = useState<DetailTab>(initialRoute.tab);
  const [isGeneratingReport, setGeneratingReport] = useState(false);
  const [isGeneratingRunbook, setGeneratingRunbook] = useState(false);

  function applyRoute(route: UiRoute) {
    setResource(route.resource);
    setFilter(route.filter);
    setSelectedId(route.selectedId);
    setSelectedReportPath(route.selectedReportPath);
    setSelectedRunbookPath(route.selectedRunbookPath);
    setViewMode(route.viewMode);
    setActiveTab(route.tab);
  }

  function navigate(next: Partial<UiRoute>) {
    const route: UiRoute = {
      resource,
      filter,
      selectedId,
      selectedReportPath,
      selectedRunbookPath,
      tab: activeTab,
      viewMode,
      ...next,
    };
    applyRoute(route);
    window.history.pushState(null, "", pathForRoute(route));
  }

  async function loadList(nextFilter = filter) {
    setError("");
    const data = await api.list(nextFilter);
    setIncidents(data.incidents);
  }

  async function loadReports() {
    setError("");
    const data = await api.reports();
    setReports(data.reports);
  }

  async function loadRunbooks() {
    setError("");
    const data = await api.runbooks();
    setRunbooks(data.runbooks);
  }

  async function loadRecord(id = selectedId) {
    if (!id) {
      setRecord(null);
      return;
    }
    setError("");
    const data = await api.get(id);
    setRecord(data);
    setReport((current) => keepLoadedReportForRecord(current, data));
    setRunbook(await loadRunbookFromRecord(data));
  }

  async function loadSelectedReport(path = selectedReportPath) {
    if (!path) {
      setReport(null);
      return;
    }
    setError("");
    const incidentId = incidentIdFromReportPath(path);
    if (!incidentId) {
      throw new Error(`cannot derive source incident from report path: ${path}`);
    }
    const [data, markdown] = await Promise.all([api.get(incidentId), api.report(path)]);
    setRecord(data);
    setSelectedId(incidentId);
    setReport({ incidentId, path, markdown });
    setRunbook(await loadRunbookFromRecord(data));
  }

  async function loadSelectedRunbook(path = selectedRunbookPath) {
    if (!path) {
      setRunbook(null);
      return;
    }
    setError("");
    let summary = runbooks.find((item) => item.runbook_path === path);
    if (!summary) {
      const data = await api.runbooks();
      setRunbooks(data.runbooks);
      summary = data.runbooks.find((item) => item.runbook_path === path);
    }
    const incidentId = selectedId || summary?.incident_id || incidentIdFromRunbookPath(path);
    if (!incidentId) {
      throw new Error(`cannot find source incident for runbook path: ${path}`);
    }
    const [data, payload] = await Promise.all([api.get(incidentId), api.getRunbookPayload(incidentId)]);
    setRecord(data);
    setSelectedId(incidentId);
    setReport((current) => keepLoadedReportForRecord(current, data));
    setRunbook(payload);
  }

  useEffect(() => {
    loadList().catch((err: Error) => setError(err.message));
    loadReports().catch((err: Error) => setError(err.message));
    loadRunbooks().catch((err: Error) => setError(err.message));
  }, [filter]);

  useEffect(() => {
    if (resource === "reports") {
      loadSelectedReport().catch((err: Error) => setError(err.message));
    } else if (resource === "runbooks") {
      loadSelectedRunbook().catch((err: Error) => setError(err.message));
    } else {
      loadRecord().catch((err: Error) => setError(err.message));
    }
  }, [resource, selectedId, selectedReportPath, selectedRunbookPath]);

  useEffect(() => {
    const onPopState = () => applyRoute(routeFromLocation(window.location.pathname, window.location.search));
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  async function refreshAll() {
    await loadList();
    await loadReports();
    await loadRunbooks();
    if (resource === "reports") {
      await loadSelectedReport();
    } else if (resource === "runbooks") {
      await loadSelectedRunbook();
    } else {
      await loadRecord();
    }
  }

  useEffect(() => {
    if (autoRefreshMs === 0) return;
    const timer = window.setInterval(() => {
      refreshAll().catch((err: Error) => setError(err.message));
    }, autoRefreshMs);
    return () => window.clearInterval(timer);
  }, [autoRefreshMs, filter, selectedId]);

  const parsed = useMemo(() => parseRecord(record?.markdown ?? ""), [record]);
  const metadata = record?.metadata ?? {};
  const pendingApprovals = latestPendingApprovals(parsed.approvals);

  return (
    <div className="min-h-screen bg-zinc-100 text-zinc-950">
      <header className="border-b border-zinc-300 bg-white">
        <div className="mx-auto flex max-w-[1600px] items-center justify-between px-5 py-3">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-md bg-zinc-950 text-sm font-semibold text-white">
              KL
            </div>
            <div>
              <h1 className="text-lg font-semibold">Incident Operations</h1>
              <p className="text-xs text-zinc-500">React UI backed by record service API</p>
            </div>
          </div>
          <nav className="flex rounded-md border border-zinc-300 bg-white p-1">
            {[
              { key: "incidents", label: "Incidents" },
              { key: "reports", label: "Post-mortem reports" },
              { key: "runbooks", label: "Runbooks" },
            ].map((item) => (
              <button
                key={item.key}
                onClick={() =>
                  navigate({
                    resource: item.key as UiRoute["resource"],
                    filter: "all",
                    selectedId: null,
                    selectedReportPath: null,
                    selectedRunbookPath: null,
                    tab: item.key === "reports" ? "postmortem" : item.key === "runbooks" ? "runbook" : "activity",
                    viewMode: "internal",
                  })
                }
                className={`rounded px-3 py-1.5 text-sm font-medium ${
                  resource === item.key ? "bg-zinc-950 text-white" : "text-zinc-600 hover:bg-zinc-100"
                }`}
              >
                {item.label}
              </button>
            ))}
          </nav>
          <div className="flex items-center gap-2">
            <div className="mr-2 flex rounded-md border border-zinc-300 bg-white p-1">
              {(["internal", "public"] as const).map((mode) => (
                <button
                  key={mode}
                  onClick={() =>
                    navigate({
                      resource: "incidents",
                      selectedReportPath: null,
                      selectedRunbookPath: null,
                      viewMode: mode,
                      tab: "activity",
                    })
                  }
                  className={`rounded px-3 py-1.5 text-sm capitalize ${
                    resource === "incidents" && viewMode === mode
                      ? "bg-zinc-950 text-white"
                      : "text-zinc-600 hover:bg-zinc-100"
                  }`}
                >
                  {mode}
                </button>
              ))}
            </div>
            <div className="inline-flex overflow-hidden rounded-md border border-zinc-300 bg-white">
              <button
                className="inline-flex items-center gap-2 px-3 py-2 text-sm font-medium text-zinc-950 hover:bg-zinc-50"
                onClick={() => refreshAll().catch((err) => setError(err.message))}
              >
                <RefreshCw className="h-4 w-4" /> Refresh
              </button>
              <select
                className="border-l border-zinc-300 bg-white px-2 py-2 text-sm text-zinc-700 outline-none hover:bg-zinc-50"
                value={autoRefreshMs}
                onChange={(event) => setAutoRefreshMs(Number(event.target.value))}
                aria-label="Auto refresh interval"
              >
                {AUTO_REFRESH_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </div>
            <Button onClick={() => setManualOpen(true)}>
              <CircleDot className="h-4 w-4" /> New manual incident
            </Button>
          </div>
        </div>
      </header>

      <main className="mx-auto grid max-w-[1600px] grid-cols-1 gap-4 px-5 py-4 lg:grid-cols-[420px_1fr]">
        <aside className="min-h-[calc(100vh-92px)] border-r border-zinc-300 pr-4">
          {resource === "incidents" && (
            <>
              <div className="mb-3 flex rounded-md border border-zinc-300 bg-white p-1">
                {["active", "closed", "all"].map((item) => (
                  <button
                    key={item}
                    onClick={() => navigate({ filter: item, selectedId: null })}
                    className={`flex-1 rounded px-3 py-2 text-sm capitalize ${
                      filter === item ? "bg-zinc-950 text-white" : "text-zinc-600 hover:bg-zinc-100"
                    }`}
                  >
                    {item}
                  </button>
                ))}
              </div>
              <IncidentList
                incidents={incidents}
                selectedId={selectedId}
                onIncident={(incidentId) =>
                  navigate({
                    resource: "incidents",
                    selectedId: incidentId,
                    selectedReportPath: null,
                    selectedRunbookPath: null,
                    tab: "activity",
                    viewMode: "internal",
                  })
                }
              />
            </>
          )}
          {resource === "reports" && (
            <ReportList
              reports={reports}
              selectedReportPath={selectedReportPath}
              onReport={(summary) =>
                navigate({
                  resource: "reports",
                  filter: "all",
                  selectedId: summary.incident_id,
                  selectedReportPath: summary.report_path,
                  selectedRunbookPath: null,
                  tab: "postmortem",
                  viewMode: "internal",
                })
              }
            />
          )}
          {resource === "runbooks" && (
            <RunbookList
              runbooks={runbooks}
              selectedRunbookPath={selectedRunbookPath}
              onRunbook={(summary) =>
                navigate({
                  resource: "runbooks",
                  filter: "all",
                  selectedId: summary.incident_id,
                  selectedReportPath: null,
                  selectedRunbookPath: summary.runbook_path,
                  tab: "runbook",
                  viewMode: "internal",
                })
              }
            />
          )}
        </aside>

        <section className="min-w-0">
          {error && (
            <div className="mb-3 rounded-md border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-700">
              {error}
            </div>
          )}
          {resource === "reports" ? (
            selectedReportPath ? (
              <ReportResourcePage
                record={record}
                report={report}
                reportPath={selectedReportPath}
              />
            ) : (
              <ReportsIndex reports={reports} onReport={(summary) =>
                navigate({
                  resource: "reports",
                  filter: "all",
                  selectedId: summary.incident_id,
                  selectedReportPath: summary.report_path,
                  selectedRunbookPath: null,
                  tab: "postmortem",
                  viewMode: "internal",
                })
              } />
            )
          ) : resource === "runbooks" ? (
            selectedRunbookPath ? (
            <RunbookResourcePage
              record={record}
              runbook={runbook}
              runbookPath={selectedRunbookPath}
              isGeneratingRunbook={isGeneratingRunbook}
              onGenerate={async () => {
                if (!record) return;
                setGeneratingRunbook(true);
                try {
                  const generated = await api.generateRunbook(record.id);
                  setRecord(generated.record);
                  setRunbook(generated);
                  setSelectedRunbookPath(generated.runbook_path);
                  window.history.replaceState(
                    null,
                    "",
                    pathForRoute({
                      resource: "runbooks",
                      filter,
                      selectedId: record.id,
                      selectedReportPath: null,
                      selectedRunbookPath: generated.runbook_path,
                      tab: "runbook",
                      viewMode: "internal",
                    }),
                  );
                  await loadList();
                  await loadRunbooks();
                } finally {
                  setGeneratingRunbook(false);
                }
              }}
              onComment={async (anchor, text) => {
                if (!record) return;
                const updated = await api.commentRunbook(record.id, {
                  anchor,
                  text,
                  author: "human_operator",
                  created_at: now(),
                });
                setRecord(updated.record);
                setRunbook(updated);
              }}
              onApprove={async () => {
                if (!record) return;
                const updated = await api.approveRunbook(record.id);
                setRecord(updated.record);
                setRunbook(updated);
                await loadList();
                await loadRunbooks();
              }}
              onRequestChanges={async () => {
                if (!record) return;
                const updated = await api.requestRunbookChanges(record.id);
                setRecord(updated.record);
                setRunbook(updated);
                await loadList();
                await loadRunbooks();
              }}
            />
            ) : (
              <RunbooksIndex runbooks={runbooks} onRunbook={(summary) =>
                navigate({
                  resource: "runbooks",
                  filter: "all",
                  selectedId: summary.incident_id,
                  selectedReportPath: null,
                  selectedRunbookPath: summary.runbook_path,
                  tab: "runbook",
                  viewMode: "internal",
                })
              } />
            )
          ) : record ? (
            viewMode === "public" ? (
              <PublicStatusPage record={record} parsed={parsed} />
            ) : (
              <IncidentDetail
                record={record}
                parsed={parsed}
                pendingApprovals={pendingApprovals}
                report={report?.markdown ?? ""}
                runbook={runbook}
                activeTab={activeTab}
                isGeneratingReport={isGeneratingReport}
                isGeneratingRunbook={isGeneratingRunbook}
                onTab={(tab) =>
                  navigate({
                    resource: "incidents",
                    selectedId: record.id,
                    selectedReportPath: null,
                    selectedRunbookPath: null,
                    tab,
                    viewMode: "internal",
                  })
                }
                onOpenRunbook={(path) =>
                  navigate({
                    resource: "runbooks",
                    selectedId: record.id,
                    selectedReportPath: null,
                    selectedRunbookPath: path,
                    tab: "runbook",
                    viewMode: "internal",
                  })
                }
                onGenerateReport={async () => {
                  setGeneratingReport(true);
                  try {
                    const generated = await api.generatePostmortem(record.id);
                    setRecord(generated.record);
                    setReport({
                      incidentId: record.id,
                      path: generated.report_path,
                      markdown: generated.markdown,
                    });
                    navigate({
                      resource: "incidents",
                      selectedId: record.id,
                      selectedReportPath: null,
                      selectedRunbookPath: null,
                      tab: "postmortem",
                      viewMode: "internal",
                    });
                    await loadList();
                    await loadReports();
                  } finally {
                    setGeneratingReport(false);
                  }
                }}
                onReport={async () => {
                  const reportPath = String(metadata.post_incident_report || "");
                  if (!reportPath) return;
                  setReport({
                    incidentId: record.id,
                    path: reportPath,
                    markdown: await api.report(reportPath),
                  });
                }}
                onGenerateRunbook={async () => {
                  setGeneratingRunbook(true);
                  try {
                    const generated = await api.generateRunbook(record.id);
                    setRecord(generated.record);
                    setRunbook(generated);
                    navigate({
                      resource: "runbooks",
                      selectedId: record.id,
                      selectedReportPath: null,
                      selectedRunbookPath: generated.runbook_path,
                      tab: "runbook",
                      viewMode: "internal",
                    });
                    await loadList();
                    await loadRunbooks();
                  } finally {
                    setGeneratingRunbook(false);
                  }
                }}
                onRunbook={async () => {
                  setRunbook(await api.getRunbookPayload(record.id));
                }}
                onRunbookComment={async (anchor, text) => {
                  const updated = await api.commentRunbook(record.id, {
                    anchor,
                    text,
                    author: "human_operator",
                    created_at: now(),
                  });
                  setRecord(updated.record);
                  setRunbook(updated);
                }}
                onApproveRunbook={async () => {
                  const updated = await api.approveRunbook(record.id);
                  setRecord(updated.record);
                  setRunbook(updated);
                  await loadList();
                  await loadRunbooks();
                }}
                onRequestRunbookChanges={async () => {
                  const updated = await api.requestRunbookChanges(record.id);
                  setRecord(updated.record);
                  setRunbook(updated);
                  await loadList();
                  await loadRunbooks();
                }}
                onApproval={async (decision) => {
                  const pending = pendingApprovals[0];
                  if (!pending) return;
                  await api.post(`/incidents/${record.id}/approvals`, {
                    requested_at: pending["Requested At"] || now(),
                    requested_by: pending["Requested By"] || "incident_commander",
                    action: pending.Action || "recovery-action",
                    approver: "human_operator",
                    decision_at: now(),
                    decision,
                    notes: decision === "approved" ? "Approved from local UI." : "Rejected from local UI.",
                  });
                  await refreshAll();
                }}
                onApproveIncident={async () => {
                  await api.post(`/incidents/${record.id}/approve`, {
                    approved_at: now(),
                    approver: "human_operator",
                    notes: "Approved incident response from local UI.",
                  });
                  await refreshAll();
                }}
                onClose={async () => {
                  await api.post(`/incidents/${record.id}/close`, {
                    closed_at: now(),
                    role: "incident_commander",
                    message: "Closed from local UI after operator review.",
                  });
                  await refreshAll();
                }}
                onReopen={async () => {
                  await api.patch(`/incidents/${record.id}`, {
                    status: "triaging",
                    current_status: "Reopened from local UI for additional review.",
                  });
                  await api.post(`/incidents/${record.id}/timeline`, {
                    timestamp: now(),
                    role: "incident_commander",
                    status: "triaging",
                    text: "Reopened from local UI.",
                  });
                  await refreshAll();
                }}
              />
            )
          ) : (
            <IncidentsIndex
              incidents={incidents}
              onIncident={(incidentId) =>
                navigate({
                  resource: "incidents",
                  selectedId: incidentId,
                  selectedReportPath: null,
                  selectedRunbookPath: null,
                  tab: "activity",
                  viewMode: "internal",
                })
              }
            />
          )}
        </section>
      </main>

      {isManualOpen && (
        <ManualIncidentModal
          onClose={() => setManualOpen(false)}
          onCreate={async (payload) => {
            const created = await api.post("/incidents", payload);
            setManualOpen(false);
            await loadList("all");
            navigate({
              resource: "incidents",
              filter: "all",
              selectedId: created.id,
              selectedReportPath: null,
              selectedRunbookPath: null,
              tab: "activity",
              viewMode: "internal",
            });
          }}
        />
      )}
    </div>
  );
}

function IncidentDetail({
  record,
  parsed,
  pendingApprovals,
  report,
  runbook,
  activeTab,
  isGeneratingReport,
  isGeneratingRunbook,
  onTab,
  onOpenRunbook,
  onGenerateReport,
  onReport,
  onGenerateRunbook,
  onRunbook,
  onRunbookComment,
  onApproveRunbook,
  onRequestRunbookChanges,
  onApproval,
  onApproveIncident,
  onClose,
  onReopen,
}: {
  record: IncidentRecord;
  parsed: ParsedRecord;
  pendingApprovals: Array<Record<string, string>>;
  report: string;
  runbook: RunbookResponse | null;
  activeTab: DetailTab;
  isGeneratingReport: boolean;
  isGeneratingRunbook: boolean;
  onTab: (tab: DetailTab) => void;
  onOpenRunbook: (path: string) => void;
  onGenerateReport: () => Promise<void>;
  onReport: () => Promise<void>;
  onGenerateRunbook: () => Promise<void>;
  onRunbook: () => Promise<void>;
  onRunbookComment: (anchor: string, text: string) => Promise<void>;
  onApproveRunbook: () => Promise<void>;
  onRequestRunbookChanges: () => Promise<void>;
  onApproval: (decision: "approved" | "rejected") => Promise<void>;
  onApproveIncident: () => Promise<void>;
  onClose: () => Promise<void>;
  onReopen: () => Promise<void>;
}) {
  const metadata = record.metadata;
  const canGenerateReport = metadata.status === "resolved" || metadata.status === "closed";
  const reportPath = String(metadata.post_incident_report || "");
  const runbookInfo = metadata.generated_runbook || null;
  const runbookPath = String(runbookInfo?.path || "");
  const hasPostmortemReport = Boolean(reportPath);
  const hasRunbook = Boolean(runbookPath);
  const loadedRunbooks = loadedRunbooksFromEvidence(parsed.evidence);
  const visibleTab =
    activeTab === "postmortem" && !hasPostmortemReport
      ? "activity"
      : activeTab === "runbook" && !hasRunbook
        ? "activity"
        : activeTab;

  async function openPostmortemTab() {
    onTab("postmortem");
    if (reportPath && !report) {
      await onReport();
    }
  }

  async function generateReport() {
    await onGenerateReport();
  }

  async function openRunbookTab() {
    if (runbookPath && !runbook?.markdown) {
      await onRunbook();
    }
    onOpenRunbook(runbookPath);
  }

  async function generateRunbook() {
    await onGenerateRunbook();
  }

  return (
    <div className="space-y-4">
      <Panel>
        <div className="mb-3 flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="mb-2 flex flex-wrap items-center gap-2">
              <StatusBadge status={metadata.status} />
              <span className="rounded bg-zinc-100 px-2 py-1 text-xs font-medium">{metadata.severity}</span>
              <span className="rounded bg-zinc-100 px-2 py-1 text-xs font-medium">{metadata.environment}</span>
            </div>
            <h2 className="break-words text-xl font-semibold">{metadata.title}</h2>
            <p className="mt-1 text-sm text-zinc-500">
              {metadata.affected_service} · {metadata.ownership?.team} · {metadata.ownership?.namespace}
            </p>
          </div>
          <div className="flex gap-2">
            {!hasPostmortemReport && canGenerateReport && (
              <Button
                variant="outline"
                onClick={generateReport}
                disabled={isGeneratingReport}
              >
                <FileText className="h-4 w-4" /> {isGeneratingReport ? "Generating" : "Generate report"}
              </Button>
            )}
            {canGenerateReport && (
              <Button
                variant="outline"
                onClick={generateRunbook}
                disabled={isGeneratingRunbook}
              >
                <FileText className="h-4 w-4" />{" "}
                {isGeneratingRunbook ? "Generating" : hasRunbook ? "Refresh runbook" : "Generate runbook"}
              </Button>
            )}
            {metadata.status === "closed" || metadata.status === "resolved" ? (
              <Button variant="outline" onClick={onReopen}>Reopen</Button>
            ) : (
              <Button variant="outline" onClick={onClose}>Close</Button>
            )}
          </div>
        </div>
        <div className="grid gap-3 md:grid-cols-3">
          <InfoTile label="First signal" value={formatTime(metadata.first_signal_at)} />
          <InfoTile label="Created" value={formatTime(metadata.created_at)} />
          <InfoTile label="Closed" value={metadata.closed_at ? formatTime(metadata.closed_at) : "Open"} />
        </div>
      </Panel>

      {(hasPostmortemReport || hasRunbook) && (
        <div className="flex rounded-md border border-zinc-300 bg-white p-1">
          <button
            onClick={() => onTab("activity")}
            className={`flex-1 rounded px-3 py-2 text-sm font-medium ${
              visibleTab === "activity" ? "bg-zinc-950 text-white" : "text-zinc-600 hover:bg-zinc-100"
            }`}
          >
            Activity
          </button>
          {hasPostmortemReport && (
            <button
              onClick={() => openPostmortemTab().catch(() => undefined)}
              className={`flex-1 rounded px-3 py-2 text-sm font-medium ${
                visibleTab === "postmortem" ? "bg-zinc-950 text-white" : "text-zinc-600 hover:bg-zinc-100"
              }`}
            >
              Post-mortem
            </button>
          )}
          {hasRunbook && (
            <button
              onClick={() => openRunbookTab().catch(() => undefined)}
              className={`flex-1 rounded px-3 py-2 text-sm font-medium ${
                visibleTab === "runbook" ? "bg-zinc-950 text-white" : "text-zinc-600 hover:bg-zinc-100"
              }`}
            >
              Runbook
            </button>
          )}
        </div>
      )}

      {visibleTab === "activity" ? (
        <>
          {metadata.status === "detected" && (
            <Panel className="border-sky-300 bg-sky-50">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2 font-semibold text-sky-950">
                    <ShieldAlert className="h-4 w-4" /> Incident approval required
                  </div>
                  <p className="mt-1 text-sm text-sky-800">
                    A configured alert matched this incident type. Approve it to trigger the incident response workflow.
                  </p>
                </div>
                <Button className="bg-sky-700 hover:bg-sky-800" onClick={onApproveIncident}>
                  <Check className="h-4 w-4" /> Approve incident
                </Button>
              </div>
            </Panel>
          )}

          {pendingApprovals.length > 0 && (
            <Panel className="border-amber-300 bg-amber-50">
              <div className="mb-3 flex items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2 font-semibold text-amber-950">
                    <ShieldAlert className="h-4 w-4" /> Pending approval
                  </div>
                  <p className="text-sm text-amber-800">
                    {pendingApprovals[0].Action || "Protected action"} requested by{" "}
                    {pendingApprovals[0]["Requested By"] || "unknown"}
                  </p>
                </div>
                <div className="flex gap-2">
                  <Button className="bg-emerald-700 hover:bg-emerald-800" onClick={() => onApproval("approved")}>
                    <Check className="h-4 w-4" /> Approve
                  </Button>
                  <Button className="bg-red-700 hover:bg-red-800" onClick={() => onApproval("rejected")}>
                    <X className="h-4 w-4" /> Reject
                  </Button>
                </div>
              </div>
              <div className="text-xs text-amber-800">{pendingApprovals[0].Notes}</div>
            </Panel>
          )}

          {loadedRunbooks.length > 0 && (
            <Panel title="Loaded runbooks">
              <div className="grid gap-2">
                {loadedRunbooks.map((item) => (
                  <button
                    key={item.path}
                    onClick={() => onOpenRunbook(item.path)}
                    className="grid gap-1 rounded-md border border-zinc-200 bg-zinc-50 p-3 text-left hover:border-zinc-500"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-medium">{item.path}</span>
                      <span className="rounded bg-emerald-100 px-2 py-1 text-xs font-medium text-emerald-800">
                        approved
                      </span>
                    </div>
                    <span className="text-sm text-zinc-600">{item.reason}</span>
                    {item.sourceIncidentId && (
                      <span className="text-xs text-zinc-500">
                        Source incident {item.sourceIncidentId}
                      </span>
                    )}
                  </button>
                ))}
              </div>
            </Panel>
          )}

          <ActivityTimelinePanel parsed={parsed} />
        </>
      ) : visibleTab === "postmortem" ? (
        <Panel title="Post-incident report">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div className="min-w-0 text-sm text-zinc-500">
              {reportPath || "No report linked."}
            </div>
            <div className="flex flex-wrap gap-2">
              <Button
                variant="outline"
                onClick={generateReport}
                disabled={!canGenerateReport || isGeneratingReport}
              >
                <FileText className="h-4 w-4" /> {isGeneratingReport ? "Generating" : "Generate report"}
              </Button>
              {reportPath && (
                <a
                  className="inline-flex items-center gap-2 rounded-md border border-zinc-300 bg-white px-3 py-2 text-sm font-medium text-zinc-950 hover:bg-zinc-50"
                  href={`/api/reports/${reportPath}`}
                  download
                >
                  <Download className="h-4 w-4" /> Download Markdown
                </a>
              )}
            </div>
          </div>
          {report && (
            <MarkdownReport markdown={report} />
          )}
        </Panel>
      ) : (
        <RunbookPanel
          runbook={runbook}
          runbookInfo={runbookInfo}
          canGenerate={canGenerateReport}
          isGenerating={isGeneratingRunbook}
          onGenerate={generateRunbook}
          onComment={onRunbookComment}
          onApprove={onApproveRunbook}
          onRequestChanges={onRequestRunbookChanges}
        />
      )}
    </div>
  );
}

function IncidentList({
  incidents,
  selectedId,
  onIncident,
}: {
  incidents: IncidentSummary[];
  selectedId: string | null;
  onIncident: (incidentId: string) => void;
}) {
  return (
    <div className="space-y-2">
      {incidents.map((incident) => (
        <button
          key={incident.id}
          onClick={() => onIncident(incident.id)}
          className={`w-full rounded-md border p-3 text-left ${
            selectedId === incident.id
              ? "border-zinc-950 bg-white shadow-sm"
              : "border-zinc-300 bg-white hover:border-zinc-500"
          }`}
        >
          <div className="mb-2 flex items-start justify-between gap-2">
            <div className="min-w-0">
              <div className="truncate text-sm font-semibold">{incident.title}</div>
              <div className="mt-1 text-xs text-zinc-500">{incident.affected_service}</div>
            </div>
            <StatusBadge status={incident.status} />
          </div>
          <div className="flex items-center justify-between text-xs text-zinc-500">
            <span>{incident.severity}</span>
            <span>{formatTime(incident.created_at)}</span>
          </div>
        </button>
      ))}
      {incidents.length === 0 && <EmptyList label="No incidents in this filter." />}
    </div>
  );
}

function ReportList({
  reports,
  selectedReportPath,
  onReport,
}: {
  reports: PostmortemReportSummary[];
  selectedReportPath: string | null;
  onReport: (summary: PostmortemReportSummary) => void;
}) {
  return (
    <div className="space-y-2">
      {reports.map((report) => (
        <button
          key={report.report_path}
          onClick={() => onReport(report)}
          className={`w-full rounded-md border p-3 text-left ${
            selectedReportPath === report.report_path
              ? "border-zinc-950 bg-white shadow-sm"
              : "border-zinc-300 bg-white hover:border-zinc-500"
          }`}
        >
          <div className="truncate text-sm font-semibold">{report.title}</div>
          <div className="mt-1 truncate text-xs text-zinc-500">{report.report_path}</div>
          <div className="mt-2 text-xs text-zinc-500">{formatTime(report.created_at)}</div>
        </button>
      ))}
      {reports.length === 0 && <EmptyList label="No post-mortem reports generated." />}
    </div>
  );
}

function RunbookList({
  runbooks,
  selectedRunbookPath,
  onRunbook,
}: {
  runbooks: RunbookSummary[];
  selectedRunbookPath: string | null;
  onRunbook: (summary: RunbookSummary) => void;
}) {
  return (
    <div className="space-y-2">
      {runbooks.map((runbook) => (
        <button
          key={runbook.runbook_path}
          onClick={() => onRunbook(runbook)}
          className={`w-full rounded-md border p-3 text-left ${
            selectedRunbookPath === runbook.runbook_path
              ? "border-zinc-950 bg-white shadow-sm"
              : "border-zinc-300 bg-white hover:border-zinc-500"
          }`}
        >
          <div className="mb-2 flex items-start justify-between gap-2">
            <div className="min-w-0">
              <div className="truncate text-sm font-semibold">{runbookSummaryTitle(runbook)}</div>
              <div className="mt-1 truncate text-xs text-zinc-500">{runbook.runbook_path}</div>
            </div>
            <span className="rounded bg-zinc-100 px-2 py-1 text-xs font-medium text-zinc-700">
              {runbook.review_state}
            </span>
          </div>
          <div className="text-xs text-zinc-500">{formatTime(runbook.created_at)}</div>
        </button>
      ))}
      {runbooks.length === 0 && <EmptyList label="No runbooks generated." />}
    </div>
  );
}

function IncidentsIndex({
  incidents,
  onIncident,
}: {
  incidents: IncidentSummary[];
  onIncident: (incidentId: string) => void;
}) {
  return (
    <Panel title="Incidents">
      <div className="grid gap-2">
        {incidents.map((incident) => (
          <button
            key={incident.id}
            onClick={() => onIncident(incident.id)}
            className="grid gap-2 rounded-md border border-zinc-200 bg-zinc-50 p-3 text-left hover:border-zinc-500"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-medium">{incident.title}</span>
              <StatusBadge status={incident.status} />
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 text-sm text-zinc-500">
              <span>{incident.affected_service}</span>
              <span>{incident.severity}</span>
              <span>{formatTime(incident.created_at)}</span>
            </div>
          </button>
        ))}
        {incidents.length === 0 && <EmptyList label="No incidents in this filter." />}
      </div>
    </Panel>
  );
}

function ReportsIndex({
  reports,
  onReport,
}: {
  reports: PostmortemReportSummary[];
  onReport: (summary: PostmortemReportSummary) => void;
}) {
  return (
    <Panel title="Post-mortem reports">
      <div className="grid gap-2">
        {reports.map((report) => (
          <button
            key={report.report_path}
            onClick={() => onReport(report)}
            className="grid gap-1 rounded-md border border-zinc-200 bg-zinc-50 p-3 text-left hover:border-zinc-500"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-medium">{report.title}</span>
              <span className="text-xs text-zinc-500">{formatTime(report.created_at)}</span>
            </div>
            <span className="text-sm text-zinc-500">{report.report_path}</span>
          </button>
        ))}
        {reports.length === 0 && <EmptyList label="No post-mortem reports generated." />}
      </div>
    </Panel>
  );
}

function RunbooksIndex({
  runbooks,
  onRunbook,
}: {
  runbooks: RunbookSummary[];
  onRunbook: (summary: RunbookSummary) => void;
}) {
  return (
    <Panel title="Runbooks">
      <div className="grid gap-2">
        {runbooks.map((runbook) => (
          <button
            key={runbook.runbook_path}
            onClick={() => onRunbook(runbook)}
            className="grid gap-1 rounded-md border border-zinc-200 bg-zinc-50 p-3 text-left hover:border-zinc-500"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-medium">{runbookSummaryTitle(runbook)}</span>
              <span className="rounded bg-zinc-100 px-2 py-1 text-xs font-medium text-zinc-700">
                {runbook.review_state}
              </span>
            </div>
            <span className="text-sm text-zinc-500">{runbook.runbook_path}</span>
            <span className="text-xs text-zinc-500">{formatTime(runbook.created_at)}</span>
          </button>
        ))}
        {runbooks.length === 0 && <EmptyList label="No runbooks generated." />}
      </div>
    </Panel>
  );
}

function runbookSummaryTitle(runbook: RunbookSummary): string {
  const title = runbook.title.trim();
  if (title && !title.startsWith(runbook.incident_id) && !title.slice(0, 4).match(/^\d{4}$/)) {
    return title;
  }
  return humanizeRunbookPath(runbook.runbook_path);
}

function ReportResourcePage({
  record,
  report,
  reportPath,
}: {
  record: IncidentRecord | null;
  report: LoadedReport | null;
  reportPath: string | null;
}) {
  return (
    <div className="space-y-4">
      <Panel>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="mb-2 text-sm font-medium text-zinc-500">Post-mortem report</div>
            <h2 className="break-words text-xl font-semibold">{reportPath || "Report"}</h2>
            {record && (
              <p className="mt-1 text-sm text-zinc-500">
                Source incident{" "}
                <a className="font-medium text-zinc-950 underline" href={`/incidents/${record.id}`}>
                  {record.id}
                </a>
              </p>
            )}
          </div>
          {reportPath && (
            <a
              className="inline-flex items-center gap-2 rounded-md border border-zinc-300 bg-white px-3 py-2 text-sm font-medium text-zinc-950 hover:bg-zinc-50"
              href={`/api/reports/${reportPath}`}
              download
            >
              <Download className="h-4 w-4" /> Download Markdown
            </a>
          )}
        </div>
      </Panel>
      {report?.markdown ? (
        <MarkdownReport markdown={report.markdown} />
      ) : (
        <EmptyList label="Report not loaded." />
      )}
    </div>
  );
}

function RunbookResourcePage({
  record,
  runbook,
  runbookPath,
  isGeneratingRunbook,
  onGenerate,
  onComment,
  onApprove,
  onRequestChanges,
}: {
  record: IncidentRecord | null;
  runbook: RunbookResponse | null;
  runbookPath: string | null;
  isGeneratingRunbook: boolean;
  onGenerate: () => Promise<void>;
  onComment: (anchor: string, text: string) => Promise<void>;
  onApprove: () => Promise<void>;
  onRequestChanges: () => Promise<void>;
}) {
  const metadata = record?.metadata ?? {};
  const canGenerate = metadata.status === "resolved" || metadata.status === "closed";
  const title = runbookDisplayTitle(runbook?.markdown, runbook?.runbook_path || runbookPath || "");
  return (
    <div className="space-y-4">
      <Panel>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="mb-2 text-sm font-medium text-zinc-500">Runbook</div>
            <h2 className="break-words text-xl font-semibold">{title}</h2>
            {record && (
              <p className="mt-1 text-sm text-zinc-500">
                Source incident{" "}
                <a className="font-medium text-zinc-950 underline" href={`/incidents/${record.id}`}>
                  {record.id}
                </a>
              </p>
            )}
          </div>
          {runbook?.runbook_path && (
            <a
              className="inline-flex items-center gap-2 rounded-md border border-zinc-300 bg-white px-3 py-2 text-sm font-medium text-zinc-950 hover:bg-zinc-50"
              href={`/api/runbooks/${runbook.runbook_path}`}
              download
            >
              <Download className="h-4 w-4" /> Download Markdown
            </a>
          )}
        </div>
      </Panel>

      {runbook || record ? (
        <RunbookPanel
          runbook={runbook}
          runbookInfo={record?.metadata.generated_runbook || null}
          canGenerate={canGenerate}
          isGenerating={isGeneratingRunbook}
          onGenerate={onGenerate}
          onComment={onComment}
          onApprove={onApprove}
          onRequestChanges={onRequestChanges}
        />
      ) : (
        <div className="rounded-md border border-dashed border-zinc-300 bg-white p-8 text-center text-sm text-zinc-500">
          Runbook not loaded.
        </div>
      )}
    </div>
  );
}

function runbookDisplayTitle(markdown: string | undefined, path: string): string {
  const markdownTitle = markdown
    ?.split("\n")
    .map((line) => line.trim())
    .find((line) => line.startsWith("# Runbook: "));
  if (markdownTitle) return markdownTitle.replace(/^# Runbook:\s*/, "");
  if (!path) return "Runbook";
  return humanizeRunbookPath(path);
}

function humanizeRunbookPath(path: string): string {
  const base = path
    .replace(/\.pending\.md$/, "")
    .replace(/\.md$/, "")
    .replace(/-runbook$/, "");
  const words = base.split(/[-_.:]+/).filter(Boolean);
  if (!words.length) return "Runbook";
  return words.map((word) => word.charAt(0).toUpperCase() + word.slice(1)).join(" ");
}

function RunbookPanel({
  runbook,
  runbookInfo,
  canGenerate,
  isGenerating,
  onGenerate,
  onComment,
  onApprove,
  onRequestChanges,
}: {
  runbook: RunbookResponse | null;
  runbookInfo: Record<string, any> | null;
  canGenerate: boolean;
  isGenerating: boolean;
  onGenerate: () => Promise<void>;
  onComment: (anchor: string, text: string) => Promise<void>;
  onApprove: () => Promise<void>;
  onRequestChanges: () => Promise<void>;
}) {
  const state = runbook?.review_state || runbookInfo?.review_state || "candidate";
  const path = runbook?.runbook_path || runbookInfo?.path || "";
  const pendingPath = runbook?.pending_path || runbookInfo?.pending_path || "";
  return (
    <Panel title="Runbook review">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0 text-sm text-zinc-500">
          <span>{path || "No runbook linked."}</span>
          <span className="ml-2 rounded bg-zinc-100 px-2 py-1 text-xs font-medium text-zinc-700">
            {state}
          </span>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            onClick={onGenerate}
            disabled={!canGenerate || isGenerating}
          >
            <FileText className="h-4 w-4" />{" "}
            {isGenerating ? "Generating" : path ? "Refresh runbook" : "Generate runbook"}
          </Button>
          {(state === "candidate" || pendingPath || state === "changes_requested") && (
            <>
              <Button className="bg-emerald-700 hover:bg-emerald-800" onClick={onApprove}>
                <Check className="h-4 w-4" /> Approve
              </Button>
              <Button className="bg-red-700 hover:bg-red-800" onClick={onRequestChanges}>
                <X className="h-4 w-4" /> Request changes
              </Button>
            </>
          )}
          {path && (
            <a
              className="inline-flex items-center gap-2 rounded-md border border-zinc-300 bg-white px-3 py-2 text-sm font-medium text-zinc-950 hover:bg-zinc-50"
              href={`/api/runbooks/${path}`}
              download
            >
              <Download className="h-4 w-4" /> Download Markdown
            </a>
          )}
        </div>
      </div>

      {pendingPath && (
        <div className="mb-4 rounded-md border border-amber-300 bg-amber-50 p-3">
          <div className="mb-2 text-sm font-semibold text-amber-950">Pending refresh diff</div>
          <pre className="max-h-72 overflow-auto rounded-md bg-white p-3 text-xs leading-5 text-zinc-800">
            {runbook?.diff_markdown || "Diff is available after refreshing in this session."}
          </pre>
        </div>
      )}

      {runbook?.comments && runbook.comments.length > 0 && (
        <div className="mb-4 grid gap-2">
          {runbook.comments.map((item) => (
            <div key={item.id} className="rounded-md border border-zinc-200 bg-zinc-50 p-3 text-sm">
              <div className="mb-1 flex flex-wrap items-center gap-2 text-xs text-zinc-500">
                <span className="font-medium text-zinc-700">{item.anchor}</span>
                <span>{item.author}</span>
                <span>{formatTime(item.created_at)}</span>
              </div>
              <div>{item.text}</div>
            </div>
          ))}
        </div>
      )}

      {runbook?.markdown ? (
          <MarkdownReport
            markdown={runbook.markdown}
            comments={runbook.comments}
            onComment={path ? onComment : undefined}
          />
      ) : (
        <div className="rounded-md border border-dashed border-zinc-300 bg-white p-4 text-sm text-zinc-500">
          Generate or open a runbook to review it.
        </div>
      )}
    </Panel>
  );
}

function PublicStatusPage({ record, parsed }: { record: IncidentRecord; parsed: ParsedRecord }) {
  const metadata = record.metadata;
  const publicUpdates = parsed.communications
    .filter((row) => (row.Audience || "").toLowerCase() === "public")
    .map((row) => ({
      time: row.Time || "",
      ...parsePublicCommunication(row.Message || ""),
    }))
    .reverse();
  const publicTimeline = publicUpdates.length > 0 ? publicUpdates : derivePublicTimeline(parsed.timeline, metadata);
  const latest = publicUpdates[0];
  const fallbackStatus = publicStatusFromIncident(record, parsed);
  const publicStatus = latest?.status || fallbackStatus;
  const components = latest?.components || metadata.affected_service || "Affected service";
  return (
    <div className="space-y-4">
      <Panel>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="mb-2 text-sm font-medium text-zinc-500">Public Status</div>
            <h2 className="text-2xl font-semibold">{publicStatusLabel(publicStatus)}</h2>
            <p className="mt-2 max-w-3xl text-sm text-zinc-600">
              {latest?.message || "No public update has been published for this incident yet."}
            </p>
          </div>
          <StatusBadge status={publicStatus} />
        </div>
      </Panel>

      <div className="grid gap-4 md:grid-cols-3">
        <InfoTile label="Components" value={components} />
        <InfoTile label="Impact" value={latest?.impact || publicImpactFromStatus(publicStatus)} />
        <InfoTile label="Last update" value={publicTimeline[0]?.time ? formatTime(publicTimeline[0].time) : "Pending"} />
      </div>

      <Panel title="Updates">
        <div className="space-y-3">
          {publicTimeline.map((update, index) => (
            <div key={index} className="rounded-md border border-zinc-200 bg-zinc-50 p-3">
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                <StatusBadge status={update.status} />
                <span className="text-xs text-zinc-500">{formatTime(update.time)}</span>
              </div>
              <p className="text-sm font-medium">{update.message}</p>
              {update.impact && <p className="mt-1 text-sm text-zinc-600">{update.impact}</p>}
            </div>
          ))}
          {publicTimeline.length === 0 && (
            <div className="rounded-md border border-dashed border-zinc-300 bg-white p-4 text-sm text-zinc-500">
              No public status updates yet.
            </div>
          )}
        </div>
      </Panel>
    </div>
  );
}

function ManualIncidentModal({
  onClose,
  onCreate,
}: {
  onClose: () => void;
  onCreate: (payload: unknown) => Promise<void>;
}) {
  const [service, setService] = useState("frontend-proxy");
  const [type, setType] = useState("manual-demo-incident");
  const [severity, setSeverity] = useState("sev3");
  const [summary, setSummary] = useState("Manual demo incident created from the UI.");
  const [error, setError] = useState("");
  return (
    <div className="fixed inset-0 z-20 flex items-center justify-center bg-black/40 p-4">
      <div className="w-full max-w-xl rounded-md border border-zinc-300 bg-white p-4 shadow-xl">
        <div className="mb-4 flex items-center justify-between">
          <h3 className="text-lg font-semibold">New manual incident</h3>
          <button className="rounded px-2 py-1 text-sm hover:bg-zinc-100" onClick={onClose}>
            Close
          </button>
        </div>
        {error && <div className="mb-3 rounded-md border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-700">{error}</div>}
        <div className="grid gap-3">
          <Field label="Incident type" value={type} onChange={setType} />
          <Field label="Affected service" value={service} onChange={setService} />
          <label className="grid gap-1 text-sm">
            <span className="font-medium">Severity</span>
            <select className="rounded-md border border-zinc-300 px-3 py-2" value={severity} onChange={(event) => setSeverity(event.target.value)}>
              <option>sev1</option>
              <option>sev2</option>
              <option>sev3</option>
              <option>sev4</option>
            </select>
          </label>
          <label className="grid gap-1 text-sm">
            <span className="font-medium">Summary</span>
            <textarea className="min-h-24 rounded-md border border-zinc-300 px-3 py-2" value={summary} onChange={(event) => setSummary(event.target.value)} />
          </label>
        </div>
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button
            onClick={() => {
              onCreate({
                incident_type_id: type,
                severity,
                affected_service: service,
                environment: "local",
                ownership: { team: "demo-platform", namespace: "otel-demo" },
                roles: {
                  commander: "incident_commander",
                  investigation: "operations_lead",
                  operations: "operations_lead",
                  communications: "communications_lead",
                },
                signals: [{ source: "manual", name: "ManualIncident", observed_at: now() }],
                resources: [{ api_version: "v1", kind: "Service", namespace: "otel-demo", name: service }],
                summary,
                current_status: "Manual incident created from the UI.",
              }).catch((err: Error) => setError(err.message));
            }}
          >
            Create
          </Button>
        </div>
      </div>
    </div>
  );
}

function Button({
  children,
  onClick,
  variant = "default",
  className = "",
  disabled = false,
}: {
  children: React.ReactNode;
  onClick?: () => void;
  variant?: "default" | "outline";
  className?: string;
  disabled?: boolean;
}) {
  const base = "inline-flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium disabled:opacity-50";
  const styles =
    variant === "outline"
      ? "border border-zinc-300 bg-white text-zinc-950 hover:bg-zinc-50"
      : "bg-zinc-950 text-white hover:bg-zinc-800";
  return (
    <button className={`${base} ${styles} ${className}`} onClick={onClick} disabled={disabled}>
      {children}
    </button>
  );
}

function Field({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <label className="grid gap-1 text-sm">
      <span className="font-medium">{label}</span>
      <input className="rounded-md border border-zinc-300 px-3 py-2" value={value} onChange={(event) => onChange(event.target.value)} />
    </label>
  );
}

function Panel({ title, children, className = "" }: { title?: string; children: React.ReactNode; className?: string }) {
  return (
    <section className={`rounded-md border border-zinc-300 bg-white p-4 ${className}`}>
      {title && <h3 className="mb-3 text-sm font-semibold uppercase tracking-wide text-zinc-500">{title}</h3>}
      {children}
    </section>
  );
}

function EmptyList({ label }: { label: string }) {
  return (
    <div className="rounded-md border border-dashed border-zinc-300 bg-white p-4 text-sm text-zinc-500">
      {label}
    </div>
  );
}

function TablePanel({ title, rows }: { title: string; rows: Array<Record<string, string>> }) {
  return (
    <Panel title={title}>
      {rows.length > 0 ? (
        <div className="max-h-80 overflow-auto">
          <table className="w-full border-collapse text-left text-sm">
            <thead className="sticky top-0 bg-zinc-100">
              <tr>
                {Object.keys(rows[0]).map((key) => (
                  <th key={key} className="border-b border-zinc-300 px-2 py-2 font-medium text-zinc-600">
                    {key}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, index) => (
                <tr key={index} className="border-b border-zinc-200">
                  {Object.values(row).map((value, cell) => (
                    <td key={cell} className="max-w-80 px-2 py-2 align-top">
                      {value}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="text-sm text-zinc-500">No entries.</div>
      )}
    </Panel>
  );
}

type ActivityEvent = {
  id: string;
  time: string;
  role: string;
  status: string;
  type: string;
  summary: string;
  details: Array<{ label: string; value: string; code?: boolean }>;
};

function ActivityTimelinePanel({ parsed }: { parsed: ParsedRecord }) {
  const [selected, setSelected] = useState<ActivityEvent | null>(null);
  const events = buildActivityEvents(parsed);
  return (
    <Panel title="Timeline">
      {events.length > 0 ? (
        <div className="overflow-auto rounded-md border border-zinc-200">
          <table className="min-w-[980px] w-full border-collapse text-left text-sm">
            <thead className="bg-zinc-100 text-xs uppercase tracking-wide text-zinc-500">
              <tr>
                <th className="w-36 border-b border-zinc-200 px-3 py-2 font-semibold">Time</th>
                <th className="w-32 border-b border-zinc-200 px-3 py-2 font-semibold">Role</th>
                <th className="w-28 border-b border-zinc-200 px-3 py-2 font-semibold">Type</th>
                <th className="w-32 border-b border-zinc-200 px-3 py-2 font-semibold">State</th>
                <th className="border-b border-zinc-200 px-3 py-2 font-semibold">Event</th>
                <th className="w-20 border-b border-zinc-200 px-3 py-2 font-semibold"></th>
              </tr>
            </thead>
            <tbody>
              {events.map((event) => (
                <tr key={event.id} className="border-b border-zinc-100 last:border-b-0">
                  <td className="px-3 py-3 align-top text-xs text-zinc-500">{formatTime(event.time)}</td>
                  <td className="px-3 py-3 align-top font-medium">{event.role || "unknown"}</td>
                  <td className="px-3 py-3 align-top">
                    <span className="rounded bg-zinc-100 px-2 py-1 text-xs font-medium text-zinc-700">
                      {event.type}
                    </span>
                  </td>
                  <td className="px-3 py-3 align-top">
                    <StatusBadge status={event.status} />
                  </td>
                  <td className="min-w-0 px-3 py-3 align-top">
                    <EventSummary event={event} />
                  </td>
                  <td className="px-3 py-3 align-top">
                    {eventNeedsDialog(event) && (
                      <button
                        type="button"
                        className="rounded-md border border-zinc-300 bg-white px-2 py-1 text-xs font-medium text-zinc-700 hover:bg-zinc-50"
                        onClick={() => setSelected(event)}
                      >
                        View
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="text-sm text-zinc-500">No timeline entries.</div>
      )}
      {selected && <ActivityEventDialog event={selected} onClose={() => setSelected(null)} />}
    </Panel>
  );
}

function EventSummary({ event }: { event: ActivityEvent }) {
  const compact = compactEventText(event.summary);
  return <div className="leading-6">{renderInlineMarkdown(compact)}</div>;
}

function ActivityEventDialog({ event, onClose }: { event: ActivityEvent; onClose: () => void }) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 p-4">
      <div className="max-h-[85vh] w-full max-w-4xl overflow-hidden rounded-md border border-zinc-300 bg-white shadow-xl">
        <div className="flex items-start justify-between gap-4 border-b border-zinc-200 p-4">
          <div className="min-w-0">
            <div className="mb-2 flex flex-wrap items-center gap-2">
              <span className="rounded bg-zinc-100 px-2 py-1 text-xs font-medium text-zinc-700">{event.type}</span>
              <StatusBadge status={event.status} />
              <span className="text-xs text-zinc-500">{formatTime(event.time)}</span>
              <span className="text-xs font-medium text-zinc-700">{event.role}</span>
            </div>
            <h3 className="break-words text-lg font-semibold">{plainText(compactEventText(event.summary))}</h3>
          </div>
          <button
            type="button"
            className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-md border border-zinc-300 bg-white text-zinc-600 hover:bg-zinc-50"
            onClick={onClose}
            aria-label="Close details"
            title="Close details"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="max-h-[70vh] overflow-auto p-4">
          <div className="grid gap-4">
            {event.details.map((detail) => (
              <div key={detail.label} className="grid gap-1">
                <div className="text-xs font-semibold uppercase tracking-wide text-zinc-500">{detail.label}</div>
                {detail.code ? (
                  <pre className="overflow-auto rounded-md bg-zinc-950 p-3 font-mono text-xs leading-5 text-zinc-50">
                    {detail.value}
                  </pre>
                ) : (
                  <FormattedDetailText text={detail.value} />
                )}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

function FormattedDetailText({ text }: { text: string }) {
  const blocks = detailTextBlocks(text);
  return (
    <div className="grid gap-2 text-sm leading-6 text-zinc-800">
      {blocks.map((block, index) => {
        if (block.type === "code") {
          return (
            <pre key={index} className="overflow-auto rounded-md bg-zinc-950 p-3 font-mono text-xs leading-5 text-zinc-50">
              {block.text}
            </pre>
          );
        }
        if (block.type === "list") {
          return (
            <ol key={index} className="list-decimal space-y-1 pl-5">
              {block.items.map((item, itemIndex) => (
                <li key={itemIndex}>{renderInlineMarkdown(item)}</li>
              ))}
            </ol>
          );
        }
        return <p key={index}>{renderInlineMarkdown(block.text)}</p>;
      })}
    </div>
  );
}

function buildActivityEvents(parsed: ParsedRecord): ActivityEvent[] {
  const events: ActivityEvent[] = [];
  parsed.timeline.forEach((item, index) => {
    events.push({
      id: `timeline-${index}`,
      time: item.time,
      role: item.role,
      status: item.status,
      type: "timeline",
      summary: item.text,
      details: [{ label: "Timeline entry", value: item.text }],
    });
  });
  parsed.decisions.forEach((row, index) => {
    events.push({
      id: `decision-${index}`,
      time: row.Time || "",
      role: row.Role || "",
      status: "decision",
      type: "decision",
      summary: row.Decision || "",
      details: detailRows([
        ["Decision", row.Decision],
        ["Rationale", row.Rationale],
        ["Outcome", row.Outcome],
      ]),
    });
  });
  parsed.actions.forEach((row, index) => {
    events.push({
      id: `action-${index}`,
      time: row.Time || "",
      role: row.Role || "",
      status: resultStatus(row.Result),
      type: "action",
      summary: row.Action || row.Result || "",
      details: detailRows([
        ["Action", row.Action],
        ["Command", row.Command, true],
        ["Result", row.Result],
      ]),
    });
  });
  parsed.approvals.forEach((row, index) => {
    const decision = row.Decision || "pending";
    events.push({
      id: `approval-${index}`,
      time: row["Decision At"] || row["Requested At"] || "",
      role: row.Approver || row["Requested By"] || "",
      status: decision || "pending",
      type: "approval",
      summary: `${row.Action || "Approval"} ${decision ? `(${decision})` : ""}`.trim(),
      details: detailRows([
        ["Requested at", row["Requested At"]],
        ["Requested by", row["Requested By"]],
        ["Action", row.Action],
        ["Approver", row.Approver],
        ["Decision at", row["Decision At"]],
        ["Decision", row.Decision],
        ["Notes", row.Notes],
      ]),
    });
  });
  parsed.evidence.forEach((row, index) => {
    events.push({
      id: `evidence-${index}`,
      time: row.Time || "",
      role: row.Role || "",
      status: row.Type || "evidence",
      type: "evidence",
      summary: row.Summary || row.Reference || "",
      details: detailRows([
        ["Type", row.Type],
        ["Reference", row.Reference, looksLikeCommand(row.Reference || "")],
        ["Summary", row.Summary],
      ]),
    });
  });
  parsed.communications.forEach((row, index) => {
    events.push({
      id: `communication-${index}`,
      time: row.Time || "",
      role: row.Role || "",
      status: row.Audience || "communication",
      type: "communication",
      summary: row.Message || "",
      details: detailRows([
        ["Audience", row.Audience],
        ["Message", row.Message],
      ]),
    });
  });
  return events.sort((a, b) => eventSortKey(a).localeCompare(eventSortKey(b)));
}

function detailRows(rows: Array<[string, string | undefined, boolean?]>): ActivityEvent["details"] {
  return rows
    .filter(([, value]) => Boolean(value))
    .map(([label, value, code]) => ({ label, value: value || "", code: Boolean(code) }));
}

function eventSortKey(event: ActivityEvent): string {
  return `${normalizeSortTime(event.time)}-${event.id}`;
}

function normalizeSortTime(value: string): string {
  const timestamp = Date.parse(value);
  if (Number.isNaN(timestamp)) return value || "9999";
  return new Date(timestamp).toISOString();
}

function resultStatus(result: string): string {
  const lower = (result || "").toLowerCase();
  if (lower.startsWith("failed") || lower.includes(" rejected")) return "blocked";
  if (lower.includes("pending") || lower.includes("awaiting")) return "awaiting_approval";
  if (lower.includes("recovered") || lower.includes("restored") || lower.includes("cleared")) return "resolved";
  return "action";
}

function eventNeedsDialog(event: ActivityEvent): boolean {
  return (
    event.summary.length > 150 ||
    event.details.length > 1 ||
    event.details.some((detail) => detail.code || detail.value.length > 120 || hasStructuredText(detail.value))
  );
}

function compactEventText(text: string): string {
  const cleaned = text.replace(/\s+/g, " ").trim();
  if (cleaned.length <= 180) return cleaned;
  return `${cleaned.slice(0, 177).trim()}...`;
}

function plainText(text: string): string {
  return text.replace(/`([^`]+)`/g, "$1").replace(/\[([^\]]+)\]\([^)]+\)/g, "$1");
}

type DetailBlock =
  | { type: "paragraph"; text: string }
  | { type: "list"; items: string[] }
  | { type: "code"; text: string };

function detailTextBlocks(text: string): DetailBlock[] {
  const blocks: DetailBlock[] = [];
  const structured = extractBracketedList(text);
  if (structured.before) blocks.push({ type: "paragraph", text: structured.before });
  structured.lists.forEach((items) => blocks.push({ type: "list", items }));
  if (structured.after) blocks.push({ type: "paragraph", text: structured.after });
  if (blocks.length > 0) return blocks;
  if (looksLikeCommand(text)) return [{ type: "code", text }];
  return text
    .split(/\n{2,}/)
    .map((part) => part.trim())
    .filter(Boolean)
    .map((part) => ({ type: "paragraph", text: part }));
}

function extractBracketedList(text: string): { before: string; lists: string[][]; after: string } {
  const listMatches = Array.from(text.matchAll(/(?:steps|scripts|commands?):?\s*=?\s*\[([^\]]+)\]/gi));
  if (listMatches.length === 0) return { before: "", lists: [], after: "" };
  const first = listMatches[0];
  const last = listMatches[listMatches.length - 1];
  const before = text.slice(0, first.index).trim();
  const after = text.slice((last.index || 0) + last[0].length).trim();
  const lists = listMatches.map((match) =>
    match[1]
      .split(/;\s*(?=\d+\.|\w)|\s+\|\s+/)
      .map((item) => item.trim())
      .filter(Boolean),
  );
  return { before, lists, after };
}

function hasStructuredText(text: string): boolean {
  return /(?:steps|scripts|commands?):?\s*=?\s*\[[^\]]+\]/i.test(text) || looksLikeCommand(text);
}

function looksLikeCommand(text: string): boolean {
  return /(^|\s)(kubectl|helm|make|chaos\/|\.\/scripts\/)/.test(text);
}

function MarkdownReport({
  markdown,
  comments = [],
  onComment,
}: {
  markdown: string;
  comments?: RunbookComment[];
  onComment?: (anchor: string, text: string) => Promise<void>;
}) {
  const blocks = parseMarkdownBlocks(markdown);
  return (
    <article className="min-h-[28rem] rounded-md border border-zinc-200 bg-zinc-50 p-5 text-sm text-zinc-800">
      <div className="space-y-4">
        {blocks.map((block, index) => {
          if (block.type === "heading") {
            const anchoredComments = commentsForAnchor(comments, block.text);
            if (block.level === 1) {
              return (
                <React.Fragment key={index}>
                  <div className="group flex items-start gap-2 border-b border-zinc-300 pb-3">
                    <h1 className="min-w-0 flex-1 text-2xl font-semibold text-zinc-950">
                      {renderInlineMarkdown(block.text)}
                    </h1>
                    <AnchorButton anchor={block.text} onComment={onComment} />
                  </div>
                  <InlineComments comments={anchoredComments} />
                </React.Fragment>
              );
            }
            if (block.level === 2) {
              return (
                <React.Fragment key={index}>
                  <div className="group flex items-start gap-2 pt-2">
                    <h2 className="min-w-0 flex-1 text-lg font-semibold text-zinc-950">
                      {renderInlineMarkdown(block.text)}
                    </h2>
                    <AnchorButton anchor={block.text} onComment={onComment} />
                  </div>
                  <InlineComments comments={anchoredComments} />
                </React.Fragment>
              );
            }
            return (
              <React.Fragment key={index}>
                <div className="group flex items-start gap-2">
                  <h3 className="min-w-0 flex-1 text-sm font-semibold uppercase tracking-wide text-zinc-500">
                    {renderInlineMarkdown(block.text)}
                  </h3>
                  <AnchorButton anchor={block.text} onComment={onComment} />
                </div>
                <InlineComments comments={anchoredComments} />
              </React.Fragment>
            );
          }
          if (block.type === "list") {
            const ListTag = block.ordered ? "ol" : "ul";
            return (
              <ListTag key={index} className="space-y-1 pl-5">
                {block.items.map((item, itemIndex) => (
                  <li
                    key={itemIndex}
                    className={`${block.ordered ? "list-decimal" : "list-disc"} leading-6`}
                  >
                    <div className="group flex items-start gap-2">
                      <span className="min-w-0 flex-1">{renderInlineMarkdown(item)}</span>
                      <AnchorButton anchor={item} onComment={onComment} />
                    </div>
                    <InlineComments comments={commentsForAnchor(comments, item)} />
                  </li>
                ))}
              </ListTag>
            );
          }
          if (block.type === "table") {
            return (
              <MarkdownTable
                key={index}
                rows={block.rows}
                comments={comments}
                onComment={onComment}
              />
            );
          }
          const anchoredComments = commentsForAnchor(comments, block.text);
          return (
            <React.Fragment key={index}>
              <div className="group flex items-start gap-2">
                <p className="min-w-0 flex-1 leading-6">
                  {renderInlineMarkdown(block.text)}
                </p>
                <AnchorButton anchor={block.text} onComment={onComment} />
              </div>
              <InlineComments comments={anchoredComments} />
            </React.Fragment>
          );
        })}
      </div>
    </article>
  );
}

function InlineComments({ comments }: { comments: RunbookComment[] }) {
  if (comments.length === 0) return null;
  return (
    <div className="rounded-md border border-sky-200 bg-sky-50 p-3">
      <div className="mb-2 text-xs font-semibold uppercase text-sky-800">Review comments</div>
      <div className="grid gap-2">
        {comments.map((comment) => (
          <div key={comment.id} className="text-sm text-sky-950">
            <span className="font-medium">{comment.author}</span>{" "}
            <span className="text-xs text-sky-700">{formatTime(comment.created_at)}</span>
            <div>{comment.text}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

function AnchorButton({
  anchor,
  onComment,
}: {
  anchor: string;
  onComment?: (anchor: string, text: string) => Promise<void>;
}) {
  const [isOpen, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [isSaving, setSaving] = useState(false);
  if (!onComment) return null;
  return (
    <div className="relative">
      <button
        type="button"
        className="mt-0.5 inline-flex h-7 w-7 shrink-0 items-center justify-center rounded border border-zinc-300 bg-white text-zinc-500 opacity-0 hover:bg-zinc-100 hover:text-zinc-950 focus:opacity-100 group-hover:opacity-100"
        onClick={() => setOpen((current) => !current)}
        title="Comment on this line"
        aria-label="Comment on this line"
      >
        <MessageSquare className="h-3.5 w-3.5" />
      </button>
      {isOpen && (
        <div className="absolute right-0 top-8 z-10 w-80 rounded-md border border-zinc-300 bg-white p-3 shadow-xl">
          <div className="mb-2 truncate text-xs font-medium text-zinc-500">{anchor}</div>
          <textarea
            className="min-h-24 w-full rounded-md border border-zinc-300 px-3 py-2 text-sm outline-none focus:border-zinc-500"
            value={text}
            onChange={(event) => setText(event.target.value)}
            autoFocus
          />
          <div className="mt-2 flex justify-end gap-2">
            <Button variant="outline" onClick={() => setOpen(false)} disabled={isSaving}>
              Cancel
            </Button>
            <Button
              onClick={() => {
                const comment = text.trim();
                if (!comment) return;
                setSaving(true);
                onComment(anchor, comment)
                  .then(() => {
                    setText("");
                    setOpen(false);
                  })
                  .finally(() => setSaving(false));
              }}
              disabled={isSaving || !text.trim()}
            >
              Save
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}

function MarkdownTable({
  rows,
  comments = [],
  onComment,
}: {
  rows: string[][];
  comments?: RunbookComment[];
  onComment?: (anchor: string, text: string) => Promise<void>;
}) {
  if (rows.length < 2) return null;
  const [headers, , ...bodyRows] = rows;
  return (
    <div className="overflow-auto rounded-md border border-zinc-300 bg-white">
      <table className="w-full border-collapse text-left text-sm">
        <thead className="bg-zinc-100">
          <tr>
            {headers.map((header, index) => (
              <th key={index} className="border-b border-zinc-300 px-3 py-2 font-medium text-zinc-700">
                {renderInlineMarkdown(header)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {bodyRows.map((row, rowIndex) => {
            const rowAnchor = row.join(" | ");
            const rowComments = commentsForAnchor(comments, rowAnchor);
            return (
              <React.Fragment key={rowIndex}>
                <tr className="group border-b border-zinc-200 last:border-b-0">
                  {headers.map((_, cellIndex) => (
                    <td key={cellIndex} className="max-w-96 px-3 py-2 align-top leading-6">
                      {renderInlineMarkdown(row[cellIndex] || "")}
                    </td>
                  ))}
                  {onComment && (
                    <td className="w-10 px-2 py-2 align-top">
                      <AnchorButton anchor={rowAnchor} onComment={onComment} />
                    </td>
                  )}
                </tr>
                {rowComments.length > 0 && (
                  <tr>
                    <td colSpan={headers.length + (onComment ? 1 : 0)} className="px-3 py-2">
                      <InlineComments comments={rowComments} />
                    </td>
                  </tr>
                )}
              </React.Fragment>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function InfoTile({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md border border-zinc-200 bg-zinc-50 p-3">
      <div className="text-xs text-zinc-500">{label}</div>
      <div className="mt-1 text-sm font-medium">{value}</div>
    </div>
  );
}

function StatusBadge({ status }: { status: string }) {
  const palette: Record<string, string> = {
    detected: "bg-sky-100 text-sky-800",
    triggered: "bg-cyan-100 text-cyan-800",
    triaging: "bg-indigo-100 text-indigo-800",
    investigating: "bg-sky-100 text-sky-800",
    identified: "bg-indigo-100 text-indigo-800",
    awaiting_approval: "bg-amber-100 text-amber-900",
    mitigating: "bg-amber-100 text-amber-900",
    monitoring: "bg-violet-100 text-violet-800",
    resolved: "bg-emerald-100 text-emerald-800",
    closed: "bg-zinc-200 text-zinc-700",
    blocked: "bg-red-100 text-red-800",
    action: "bg-blue-100 text-blue-800",
    approval: "bg-amber-100 text-amber-900",
    approved: "bg-emerald-100 text-emerald-800",
    rejected: "bg-red-100 text-red-800",
    pending: "bg-amber-100 text-amber-900",
    decision: "bg-purple-100 text-purple-800",
    evidence: "bg-teal-100 text-teal-800",
    communication: "bg-slate-100 text-slate-800",
    prometheus: "bg-teal-100 text-teal-800",
    public: "bg-slate-100 text-slate-800",
    internal: "bg-zinc-100 text-zinc-700",
  };
  return (
    <span className={`inline-flex w-fit rounded px-2 py-1 text-xs font-medium ${palette[status] || "bg-zinc-100 text-zinc-700"}`}>
      {status || "unknown"}
    </span>
  );
}

function parseRecord(markdown: string): ParsedRecord {
  return {
    timeline: parseTimeline(section(markdown, "Timeline")),
    decisions: parseTable(section(markdown, "Decisions")),
    actions: parseTable(section(markdown, "Actions")),
    approvals: parseTable(section(markdown, "Approvals")),
    evidence: parseTable(section(markdown, "Evidence")),
    communications: parseTable(section(markdown, "Communications")),
  };
}

function section(markdown: string, title: string) {
  const lines = markdown.split("\n");
  const start = lines.findIndex((line) => line === `## ${title}`);
  if (start < 0) return "";
  let end = lines.length;
  for (let index = start + 1; index < lines.length; index += 1) {
    if (lines[index].startsWith("## ")) {
      end = index;
      break;
    }
  }
  return lines.slice(start + 1, end).join("\n").trim();
}

function parseTimeline(text: string) {
  return text
    .split("\n")
    .filter((line) => line.startsWith("- "))
    .map((line) => {
      const parts = line.slice(2).split(" | ");
      return {
        time: parts[0] || "",
        role: parts[1] || "",
        status: parts[2] || "",
        text: parts.slice(3).join(" | "),
      };
    });
}

function parseTable(text: string) {
  const rows = text
    .split("\n")
    .filter((line) => line.startsWith("|"))
    .map((line) => line.split("|").slice(1, -1).map((cell) => cell.trim()));
  if (rows.length < 2) return [];
  const headers = rows[0];
  return rows
    .slice(2)
    .filter((row) => row.some(Boolean))
    .map((row) => Object.fromEntries(headers.map((header, index) => [header, row[index] || ""])));
}

function renderInlineMarkdown(text: string) {
  const nodes: React.ReactNode[] = [];
  const parts = text.split(/(\[[^\]]+\]\([^)]+\)|`[^`]+`)/g);
  parts.forEach((part, index) => {
    if (!part) return;
    if (part.startsWith("`") && part.endsWith("`")) {
      nodes.push(
        <code key={index} className="rounded bg-zinc-200 px-1 py-0.5 font-mono text-xs text-zinc-950">
          {part.slice(1, -1)}
        </code>,
      );
      return;
    }
    const link = part.match(/^\[([^\]]+)\]\(([^)]+)\)$/);
    if (link) {
      nodes.push(
        <a key={index} className="font-medium text-zinc-950 underline" href={link[2]}>
          {link[1]}
        </a>,
      );
      return;
    }
    nodes.push(part);
  });
  return nodes;
}

function latestPendingApprovals(rows: Array<Record<string, string>>) {
  const latestByAction = new Map<string, Record<string, string>>();
  rows.forEach((row) => latestByAction.set(row.Action || "__unknown__", row));
  return Array.from(latestByAction.values()).filter((row) => {
    const decision = (row.Decision || "").toLowerCase();
    return !decision || decision === "pending";
  });
}

function parsePublicCommunication(message: string) {
  const withoutMarker = message.replace(/^\[[^\]]+\]\s*/, "");
  const entries = withoutMarker.split(";").map((part) => part.trim());
  const values = new Map<string, string>();
  entries.forEach((entry) => {
    const separator = entry.indexOf("=");
    if (separator < 0) return;
    values.set(entry.slice(0, separator).trim(), entry.slice(separator + 1).trim());
  });
  return {
    status: values.get("status") || "investigating",
    components: values.get("components") || "",
    impact: values.get("impact") || "",
    message: values.get("message") || message,
    confidence: values.get("confidence") || "",
  };
}

function publicStatusFromIncident(record: IncidentRecord, parsed: ParsedRecord) {
  const status = record.metadata.status;
  if (status === "resolved" || status === "closed") return "resolved";
  if (status === "monitoring") return "monitoring";
  if (status === "awaiting_approval") {
    const pending = latestPendingApprovals(parsed.approvals)[0];
    return pending?.Action === "resolve-incident" ? "monitoring" : "identified";
  }
  if (status === "mitigating" || status === "triaging") return "identified";
  return "investigating";
}

function publicStatusLabel(status: string) {
  const labels: Record<string, string> = {
    investigating: "Investigating an issue",
    identified: "Issue identified",
    monitoring: "Monitoring recovery",
    resolved: "Incident resolved",
  };
  return labels[status] || "Service status update";
}

function publicImpactFromStatus(status: string) {
  if (status === "resolved") return "Service has recovered.";
  if (status === "monitoring") return "Service is recovering and under monitoring.";
  if (status === "identified") return "The team has identified the issue and is working on a fix.";
  return "Some users may experience degraded access.";
}

function derivePublicTimeline(
  timeline: ParsedRecord["timeline"],
  metadata: Record<string, any>,
) {
  const derived = timeline
    .map((item) => {
      const status = publicStatusFromTimelineStatus(item.status);
      if (!status) return null;
      return {
        time: item.time,
        status,
        components: String(metadata.affected_service || "Affected service"),
        impact: publicImpactFromStatus(status),
        message: publicTimelineMessage(status),
        confidence: "",
      };
    })
    .filter((item): item is NonNullable<typeof item> => Boolean(item));
  return collapseAdjacentPublicUpdates(derived).reverse();
}

function publicStatusFromTimelineStatus(status: string) {
  if (status === "detected" || status === "triggered") return "investigating";
  if (status === "triaging" || status === "awaiting_approval" || status === "mitigating") return "identified";
  if (status === "monitoring") return "monitoring";
  if (status === "resolved" || status === "closed") return "resolved";
  return "";
}

function publicTimelineMessage(status: string) {
  const messages: Record<string, string> = {
    investigating: "We are investigating an issue affecting this service.",
    identified: "The issue has been identified and the team is working on a fix.",
    monitoring: "A mitigation has been applied and we are monitoring recovery.",
    resolved: "This incident has been resolved.",
  };
  return messages[status] || "A status update is available.";
}

function collapseAdjacentPublicUpdates<T extends { status: string }>(updates: T[]) {
  return updates.filter((item, index) => index === 0 || item.status !== updates[index - 1].status);
}

function now() {
  return new Date().toISOString().replace(/\.\d{3}Z$/, "Z");
}

function formatTime(value: string) {
  if (!value) return "";
  return value.replace("T", " ").replace("Z", " UTC");
}

createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
