export type LoadedRunbookEvidence = {
  path: string;
  sourceIncidentId: string;
  reason: string;
  summary: string;
};

export function loadedRunbooksFromEvidence(
  evidence: Array<Record<string, string>>,
): LoadedRunbookEvidence[] {
  const seen = new Set<string>();
  const loaded: LoadedRunbookEvidence[] = [];
  evidence.forEach((row) => {
    if ((row.Type || "").toLowerCase() !== "runbook") return;
    const summary = row.Summary || "";
    if (!summary.includes("runbook-context-loaded:")) return;
    const metadata = parseRunbookEvidenceMetadata(summary);
    const path = (metadata?.path || row.Reference || "").trim();
    if (!path || seen.has(path)) return;
    seen.add(path);
    loaded.push({
      path,
      sourceIncidentId: metadata?.source_incident_id || "",
      reason: metadata?.reason || "approved runbook context",
      summary,
    });
  });
  return loaded;
}

function parseRunbookEvidenceMetadata(
  summary: string,
): { path?: string; source_incident_id?: string; reason?: string } | null {
  const marker = "metadata=";
  const start = summary.indexOf(marker);
  if (start < 0) return parseLegacyRunbookEvidenceMetadata(summary);
  try {
    const parsed = JSON.parse(summary.slice(start + marker.length));
    if (!parsed || typeof parsed !== "object") return null;
    return {
      path: stringValue(parsed.path),
      source_incident_id: stringValue(parsed.source_incident_id),
      reason: stringValue(parsed.reason),
    };
  } catch {
    return null;
  }
}

function parseLegacyRunbookEvidenceMetadata(
  summary: string,
): { path?: string; source_incident_id?: string; reason?: string } | null {
  const marker = "runbook-context-loaded:";
  const markerIndex = summary.indexOf(marker);
  if (markerIndex < 0) return null;
  const markerText = summary.slice(markerIndex + marker.length);
  return {
    path: markerText.split(": loaded approved runbook")[0]?.trim(),
    source_incident_id: summary.match(/source incident ([^;]+)/)?.[1]?.trim(),
    reason: summary.match(/reason=([^;|]+)/)?.[1]?.trim(),
  };
}

function stringValue(value: unknown): string {
  return typeof value === "string" ? value : "";
}
