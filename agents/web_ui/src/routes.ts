export type DetailTab = "activity" | "postmortem" | "runbook";
export type ViewMode = "internal" | "public";

export type UiRoute = {
  resource: "incidents" | "reports" | "runbooks";
  filter: string;
  selectedId: string | null;
  selectedReportPath: string | null;
  selectedRunbookPath: string | null;
  tab: DetailTab;
  viewMode: ViewMode;
};

export function routeFromLocation(pathname: string, search: string): UiRoute {
  const params = new URLSearchParams(search);
  const segments = pathname.split("/").filter(Boolean).map(decodeURIComponent);
  const filter = params.get("status") || (segments[0] ? "all" : "active");
  if (segments[0] === "reports") {
    return {
      resource: "reports",
      filter,
      selectedId: segments[1] ? incidentIdFromReportPath(segments[1]) : null,
      selectedReportPath: segments[1] || null,
      selectedRunbookPath: null,
      tab: "postmortem",
      viewMode: "internal",
    };
  }

  if (segments[0] === "runbooks") {
    return {
      resource: "runbooks",
      filter,
      selectedId: segments[1] ? incidentIdFromRunbookPath(segments[1]) : null,
      selectedReportPath: null,
      selectedRunbookPath: segments[1] || null,
      tab: "runbook",
      viewMode: "internal",
    };
  }

  if (segments[0] !== "incidents" || !segments[1]) {
    return {
      resource: "incidents",
      filter,
      selectedId: null,
      selectedReportPath: null,
      selectedRunbookPath: null,
      tab: "activity",
      viewMode: "internal",
    };
  }

  const leaf = segments[2] || "";
  const tab = leaf === "postmortem" || leaf === "runbook" ? leaf : "activity";
  return {
    resource: "incidents",
    filter,
    selectedId: segments[1],
    selectedReportPath: null,
    selectedRunbookPath: null,
    tab,
    viewMode: leaf === "public" ? "public" : "internal",
  };
}

export function pathForRoute(route: UiRoute): string {
  const status = `?status=${encodeURIComponent(route.filter)}`;
  if (route.resource === "reports") {
    if (route.selectedReportPath) {
      return `/reports/${encodeURIComponent(route.selectedReportPath)}${status}`;
    }
    return `/reports${status}`;
  }

  if (route.resource === "runbooks" && route.selectedRunbookPath) {
    return `/runbooks/${encodeURIComponent(route.selectedRunbookPath)}${status}`;
  }
  if (route.resource === "runbooks") return `/runbooks${status}`;

  if (!route.selectedId) return `/incidents${status}`;
  const id = encodeURIComponent(route.selectedId);
  if (route.viewMode === "public") return `/incidents/${id}/public${status}`;
  if (route.tab !== "activity") return `/incidents/${id}/${route.tab}${status}`;
  return `/incidents/${id}${status}`;
}

export function incidentIdFromReportPath(path: string): string | null {
  if (path.endsWith("-postmortem.md")) {
    return path.slice(0, "-postmortem.md".length * -1);
  }
  return null;
}

export function incidentIdFromRunbookPath(path: string): string | null {
  if (path.endsWith("-runbook.md")) {
    return path.slice(0, "-runbook.md".length * -1);
  }
  if (path.endsWith("-runbook.pending.md")) {
    return path.slice(0, "-runbook.pending.md".length * -1);
  }
  return null;
}
