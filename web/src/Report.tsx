import { useState } from "react";
import { ArrowLeft, ArrowUpRight, CheckCircle2, ChevronDown, CircleAlert, Download, FileCode2, GitCommitHorizontal, LockKeyhole, Scale, ScrollText, TriangleAlert } from "lucide-react";
import type { Category, Finding, Job, ReportData } from "./api";

const categories = {
  license: { name: "License", icon: Scale },
  privacy: { name: "Privacy", icon: LockKeyhole },
  terms: { name: "API terms", icon: ScrollText },
};
const outcomes = {
  PASS: { title: "No verified findings in the files checked", icon: CheckCircle2 },
  REVIEW: { title: "Findings need your review", icon: CircleAlert },
  INCOMPLETE: { title: "Some checks could not finish", icon: TriangleAlert },
};

function Evidence({ item, job, expanded }: { item: Finding; job?: Job; expanded: boolean }) {
  const {name, icon: Icon} = categories[item.kind];
  const source = item.citation;
  const file = item.path.split("/").map(encodeURIComponent).join("/");
  function location(line: number) {
    const label = <code>{item.path}:{line}</code>;
    if (!job?.sha) return label;
    const url = `https://github.com/${job.repository}/blob/${job.sha}/${file}#L${line}`;
    return <a href={url} className="text-link" target="_blank" rel="noreferrer">{label}<ArrowUpRight/></a>;
  }

  return <details open={expanded} className="paper finding">
    <summary>
      <span className={"badge " + item.kind}><Icon/>{name}</span>
      <span className="finding-title">{item.observation}</span>
      <ChevronDown className="chevron"/>
    </summary>
    <div className="evidence">
      <div className="file-line row"><FileCode2/>{location(item.line)}</div>
      {item.component && <p>Dependency <code>{item.component}</code></p>}
      {item.sourceLine && <p>Originates at {location(item.sourceLine)}</p>}
      <h3>Next step</h3><p>{item.action}</p>
      <h3>Source</h3>
      <blockquote>{source.quote}</blockquote>
      <a className="text-link" href={source.url} target="_blank" rel="noreferrer">
        {source.title} · {source.section} <ArrowUpRight/>
      </a>
      <small>{source.version}</small>
    </div>
  </details>;
}

function Downloads({ id }: {id?: string}) {
  const [error, setError] = useState("");
  async function download(file: string) {
    setError("");
    try {
      const path = id ? `/api/scans/${encodeURIComponent(id)}/artifacts` : "/demo";
      const response = await fetch(`${path}/${file}`, {signal: AbortSignal.timeout(20000)});
      if (!response.ok || response.headers.get("content-type")?.includes("text/html")) throw new Error();
      const link = document.createElement("a");
      link.href = URL.createObjectURL(await response.blob());
      link.download = file;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(link.href), 30000);
    } catch {
      setError("Download unavailable. Check your connection or rescan if the report expired.");
    }
  }
  return <>
    <div className="downloads">
      <button className="btn primary" onClick={() => download("RELEASE_GATE.md")}><Download/>Download report</button>
      <button className="btn outline" onClick={() => download("NOTICES.txt")}><Download/>Download notices</button>
    </div>
    {error && <p role="alert">{error}</p>}
  </>;
}

function Coverage({ heading, items }: {heading: string; items: string[]}) {
  if (!items.length) return null;
  return <div className="coverage">
    <h3>{heading}</h3>
    <ul>{items.map((line, i) => <li key={i}>{line}</li>)}</ul>
  </div>;
}

export function Report({ data, job, id }: {data: ReportData; job?: Job; id?: string}) {
  const [filter, setFilter] = useState<Category | "all">("all");
  const {title, icon: StatusIcon} = outcomes[data.status];
  const visible = data.findings.filter(f => filter === "all" || f.kind === filter);

  return <main className="report">
    <a href="/" className="text-link back"><ArrowLeft/>{job ? "Scan another repository" : "Scan your repository"}</a>
    <div className="report-heading">
      <h1>{job?.repository || "Sample report"}</h1>
      {job?.sha && <a className="text-link" href={`https://github.com/${job.repository}/commit/${job.sha}`} target="_blank" rel="noreferrer">
        <GitCommitHorizontal/><code>{job.sha.slice(0, 8)}</code><ArrowUpRight/>
      </a>}
    </div>
    <section className="paper summary">
      <div role="status" className={"outcome " + data.status}>
        <StatusIcon/><strong>{data.status}</strong><span>{title}</span>
      </div>
      <div className="metrics">
        <span><strong>{data.sources}</strong> Source file{data.sources !== 1 && "s"}</span>
        <span><strong>{data.manifests}</strong> Manifest{data.manifests !== 1 && "s"}</span>
        <span><strong>{data.findings.length}</strong> Finding{data.findings.length !== 1 && "s"}</span>
      </div>
      <p>Checks cover supported Python, JavaScript, TypeScript, and dependency files. Privacy checks use GDPR.</p>
      <Coverage heading="Incomplete checks" items={data.errors}/>
      <Coverage heading="Coverage limits" items={data.warnings}/>
      <Downloads id={id}/>
      {job && <small>Download now. This report expires on {new Date(job.expires * 1000).toLocaleString()} or sooner if the scanner sleeps or restarts.</small>}
    </section>
    {data.findings.length > 0 && <section aria-label="Findings">
      <div className="filters" role="group" aria-label="Filter findings">
        <button aria-pressed={filter === "all"} onClick={() => setFilter("all")}>All ({data.findings.length})</button>
        {(Object.keys(categories) as Category[]).map(key => {
          const count = data.findings.filter(f => f.kind === key).length;
          return <button key={key} aria-pressed={filter === key} disabled={!count} onClick={() => setFilter(key)}>
            {categories[key].name} ({count})
          </button>;
        })}
      </div>
      {visible.map((finding, i) => <Evidence key={filter + i} item={finding} job={job} expanded={i === 0}/>)}
    </section>}
    <p className="disclaimer">Static analysis cannot certify compliance or provide legal advice.</p>
  </main>;
}
