import { StrictMode, useRef } from "react";
import { createRoot } from "react-dom/client";
import { ArrowUpRight, FileText, Github, ScanLine, ListChecks, X } from "lucide-react";
import "@fontsource-variable/dm-sans";
import "@fontsource/instrument-serif/latin-400-italic.css";
import "./style.css";
import mark from "./mark.svg";
import { Home } from "./Home";
import { Scan } from "./Scan";
import { Report } from "./Report";
import sample from "./sample.json";
import type { ReportData } from "./api";

const steps = [
  [Github, "Paste a public GitHub link", "We pin the default branch to a specific commit so each finding links to the code we checked."],
  [ScanLine, "Follow the scan", "LegalLens reads supported source files and dependency manifests on the server. It never runs your code."],
  [ListChecks, "Review the evidence", "See the affected lines, citations and suggested actions. Download both files when ready. Reports disappear when the scanner sleeps or restarts."],
] as const;

function Header() {
  const dialog = useRef<HTMLDialogElement>(null);
  return <header className="site-head">
    <nav aria-label="Main">
      <a className="brand" href="/"><img src={mark} alt="" />LegalLens</a>
      <button className="how" onClick={() => dialog.current?.showModal()}>How it works</button>
      <a href="/sample" className="btn outline sample-nav"><FileText size={16}/>Sample report</a>
    </nav>
    <dialog ref={dialog} aria-labelledby="how-heading" onClick={e => {
      if (e.target === dialog.current) dialog.current.close();
    }}>
      <div className="dialog-inner">
        <div className="row spread"><h2 id="how-heading">How it works</h2>
          <button className="close" aria-label="Close" onClick={() => dialog.current?.close()}><X/></button>
        </div>
        {steps.map(([Icon, title, copy], i) => <div className="step" key={title}>
          <Icon/><div><h3>{i + 1}. {title}</h3><p>{copy}</p></div>
        </div>)}
        <a href="/sample" className="text-link">View sample report <ArrowUpRight/></a>
      </div>
    </dialog>
  </header>;
}

function App() {
  const path = window.location.pathname;
  const scan = path.match(/^\/scans\/([A-Za-z0-9_-]+)$/);
  const page = path === "/sample" ? <Report data={sample as ReportData} />
    : scan ? <Scan id={scan[1]} /> : <Home />;
  return <><Header/>{page}
    <footer>LegalLens <span>·</span> Static analysis for human review</footer>
  </>;
}

createRoot(document.getElementById("root")!).render(<StrictMode><App/></StrictMode>);
