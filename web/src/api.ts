export type Category = "license" | "privacy" | "terms";
export interface Finding {
  kind: Category;
  path: string;
  line: number;
  sourceLine: number | null;
  component: string;
  observation: string;
  action: string;
  citation: {
    authority: string;
    title: string;
    section: string;
    version: string;
    url: string;
    quote: string;
  };
}
export interface ReportData {
  status: "PASS" | "REVIEW" | "INCOMPLETE";
  sources: number;
  manifests: number;
  warnings: string[];
  errors: string[];
  findings: Finding[];
}
export interface Job {
  stage: "queued" | "fetching" | "scanning" | "preparing" | "complete" | "failed";
  repository: string;
  sha: string | null;
  message: string | null;
  expires: number;
}

export class ApiError extends Error {
  constructor(message: string, public status: number) {
    super(message);
  }
}

// A sleeping Render instance can take about a minute to start. Retry only
// the read-only health check, never a POST that might already have queued a job.
export async function waitForScanner() {
  const deadline = AbortSignal.timeout(120_000);
  while (!deadline.aborted) {
    try {
      const response = await fetch("/api/health", {
        headers: { Accept: "application/json" },
        cache: "no-store",
        signal: AbortSignal.any([deadline, AbortSignal.timeout(15_000)]),
      });
      if (response.ok && (await response.json()).status === "ok") return;
      if (response.status < 500) break;
    } catch {
      // A proxy may return a loading page or reset the connection during startup.
      if (deadline.aborted || !navigator.onLine) break;
    }
    await new Promise(resolve => setTimeout(resolve, 3000));
  }
  throw new ApiError("Could not reach the scanner. Try again in a moment.", 503);
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch("/api/scans" + path, {
    signal: AbortSignal.timeout(15000),
    ...init,
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new ApiError(body.detail || "The scan service is unavailable. Try again soon.", response.status);
  }
  return response.json();
}
