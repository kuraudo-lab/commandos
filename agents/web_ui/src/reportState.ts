export type LoadedReport = {
  incidentId: string;
  path: string;
  markdown: string;
};

export type ReportBearingRecord = {
  id: string;
  metadata: {
    post_incident_report?: unknown;
  };
};

export function keepLoadedReportForRecord(
  current: LoadedReport | null,
  record: ReportBearingRecord,
): LoadedReport | null {
  const reportPath = String(record.metadata.post_incident_report || "");
  return current?.incidentId === record.id && current.path === reportPath ? current : null;
}
