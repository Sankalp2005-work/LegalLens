import { useEffect, useRef, useState, type FormEvent } from "react";
import { ArrowUpRight, Check, Clock3, FileCode2, GitBranch, Globe2, LoaderCircle, LockKeyhole, Search, ShieldCheck, UserRoundCheck } from "lucide-react";
import { request, ApiError, waitForScanner } from "./api";
import { Contours } from "./Contours";
import sample from "./sample.json";

export function repositoryUrl(input: string) {
  const url = input.trim();
  if (!url) throw new Error("Paste a public GitHub repository link to start.");
  if (!/^https:\/\/github\.com\//i.test(url)) throw new Error("Use an HTTPS link from github.com.");
  const [owner, raw, ...extra] = url.slice("https://github.com/".length).replace(/\/$/, "").split("/");
  if (extra.length) throw new Error("Paste just the repository root. Remove the file, folder or branch path.");
  const repo = raw?.replace(/\.git$/i, "");
  if (!/^[a-z0-9](?:[a-z0-9-]{0,37}[a-z0-9])?$/i.test(owner) || owner.includes("--") ||
      !repo || !/^[a-z0-9._-]{1,100}$/i.test(repo) || /^\.+$/.test(repo)) {
    throw new Error("Use the format https://github.com/owner/repo without extra parameters.");
  }
  return `https://github.com/${owner}/${repo}`;
}

function RepositoryForm() {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    function focusSearch(event: KeyboardEvent) {
      if (event.key !== "/" || event.defaultPrevented || event.ctrlKey || event.metaKey ||
          event.altKey || event.isComposing || input.current?.readOnly) return;
      if (event.target instanceof HTMLElement &&
          event.target.closest("input, textarea, select, [contenteditable], dialog")) return;
      event.preventDefault();
      input.current?.focus();
    }
    window.addEventListener("keydown", focusSearch);
    return () => window.removeEventListener("keydown", focusSearch);
  }, []);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (pending) return;
    let url;
    try {
      url = repositoryUrl(input.current!.value);
    } catch (err) {
      setError((err as Error).message);
      input.current?.focus();
      return;
    }
    setPending(true);
    setError("");
    try {
      await waitForScanner();
      const { id } = await request<{id: string}>("", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ repositoryUrl: url }),
      });
      window.location.assign("/scans/" + encodeURIComponent(id));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not connect to LegalLens. Check your connection and retry.");
      setPending(false);
    }
  }

  return <form className="lookup" onSubmit={submit} noValidate>
    <div className={`search-box${error ? " invalid" : ""}`}>
      <input ref={input} aria-label="GitHub repository URL" aria-keyshortcuts="/" type="url" required
        autoComplete="off" autoCapitalize="none" spellCheck={false} readOnly={pending}
        aria-invalid={!!error} aria-describedby="form-notes form-error"
        placeholder="Paste a GitHub URL" onChange={() => setError("")}/>
      <span className="search-example" aria-hidden="true">Try “https://github.com/chalk/ansi-styles”</span>
      <button type="submit" className="search-submit" disabled={pending}
        aria-label={pending ? "Submitting" : "Scan repository"} title="Scan repository">
        {pending ? <LoaderCircle className="spin"/> : <Search strokeWidth={2.25}/>}
      </button>
      <kbd aria-hidden="true">/</kbd>
    </div>
    <div role="alert" id="form-error">{error}</div>
    {pending && <p role="status">Connecting to the scanner. After inactivity this can take about a minute.</p>}
    <div id="form-notes" className="form-notes">
      <span><Globe2/> Public repos</span><span><GitBranch/> Default branch</span>
      <span><UserRoundCheck/> No sign-in</span><span><Clock3/> Reports last up to 24h</span>
    </div>
  </form>;
}

function Preview() {
  const example = sample.findings.find(f => f.kind === "privacy")!;
  return <section className="preview" aria-labelledby="preview-title">
    <div className="preview-head row spread">
      <h2 id="preview-title">Sample finding</h2>
      <a className="text-link" href="/sample">View sample report <ArrowUpRight/></a>
    </div>
    <div className="paper preview-card">
      <div className="preview-copy">
        <span className="badge privacy"><LockKeyhole/>Privacy</span>
        <h3>{example.observation}</h3>
        <p><Check/>{example.action.split(". ")[0]}.</p>
        <a className="text-link" target="_blank" rel="noreferrer" href={example.citation.url}>
          GDPR Article 32(1)(a) <ArrowUpRight/>
        </a>
      </div>
      <div className="snippet">
        <div><FileCode2/>{example.path}<span>Python</span></div>
        <code><span><i>4</i><b>def</b> <em>record</em>(auth_token):</span>
          <span><i>5</i>    copy = auth_token</span>
          <span className="highlight"><i>6</i>    logging.<em>info</em>(copy)</span></code>
      </div>
    </div>
  </section>;
}

export function Home() {
  return <main className="home">
    <section className="hero">
      <Contours/>
      <div className="eyebrow"><ShieldCheck size={17}/> Repository scanner</div>
      <h1>Know what needs review<br/><em>before you ship.</em></h1>
      <p className="intro">Spot license, privacy, and API terms issues in your code.{" "}<br/>
        See the line, the source, and the next step.</p>
      <RepositoryForm/>
    </section>
    <Preview/>
  </main>;
}
