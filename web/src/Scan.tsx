import { useEffect, useState } from "react";
import { ArrowLeft, Check, CircleAlert, LoaderCircle, ScanLine } from "lucide-react";
import { ApiError, request, type Job, type ReportData } from "./api";
import { Report } from "./Report";

const stages = [
  ["queued", "Waiting in the queue"],
  ["fetching", "Fetching the default branch"],
  ["scanning", "Checking code and dependencies"],
  ["preparing", "Preparing the report"],
  ["complete", "Report ready"],
];

export function Scan({ id }: { id: string }) {
  const [job, setJob] = useState<Job>();
  const [report, setReport] = useState<ReportData>();
  const [error, setError] = useState("");
  const [offline, setOffline] = useState(false);

  useEffect(() => {
    let stopped = false;
    let timer: number;
    let delay = 800;
    const url = "/" + encodeURIComponent(id);
    async function poll() {
      try {
        const current = await request<Job>(url);
        if (stopped) return;
        setJob(current);
        setOffline(false);
        if (current.stage === "failed") {
          setError(current.message || "The scan failed. Please try again.");
          return;
        }
        if (current.stage === "complete") {
          const data = await request<ReportData>(url + "/report");
          if (stopped) return;
          setReport(data);
          timer = window.setTimeout(() => setError("This report has expired. Start a new scan."),
            Math.max(0, current.expires * 1000 - Date.now()));
          return;
        }
      } catch (err) {
        if (stopped) return;
        if (err instanceof ApiError && err.status < 500 && err.status !== 429) {
          setError(err.message);
          return;
        }
        setOffline(true);
      }
      timer = window.setTimeout(poll, delay);
      delay = Math.min(5000, delay * 1.5);
    }
    poll();
    return () => { stopped = true; clearTimeout(timer); };
  }, [id]);

  if (!error && job && report) return <Report data={report} job={job} id={id}/>;
  const index = stages.findIndex(([key]) => key === job?.stage);
  return <main className="scan-page paper">
    {error ? <div role="alert">
      <CircleAlert className="error-icon" size={38}/>
      <h1>Scan unavailable</h1><p>{error}</p>
      <a className="btn primary" href="/"><ArrowLeft/> Go to scanner</a>
    </div> : <>
      <ScanLine size={38}/>
      <h1>{job?.repository || "Opening your scan"}</h1>
      <p role="status">{offline ? "Connection lost. Retrying this scan…" :
        index >= 0 ? stages[index][1] : "Connecting to the scanner…"}</p>
      <ol>
        {stages.map(([key, label], i) => <li key={key} className={i <= index ? "active" : ""} aria-current={i === index ? "step" : undefined}>
          {i < index ? <Check/> : i === index ? <LoaderCircle className="spin"/> : <span>{i+1}</span>}
          {label}
        </li>)}
      </ol>
      <small>You can refresh this page to resume. Keep this link in the same browser.</small>
    </>}
  </main>;
}
