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
