import { useEffect, useState } from 'react'

export default function App() {
  const [apiStatus, setApiStatus] = useState('Checking API…')

  useEffect(() => {
    fetch('/api/health')
      .then((response) => {
        if (!response.ok) throw new Error('API request failed')
        return response.json()
      })
      .then((data) => setApiStatus(data.status === 'ok' ? 'API connected' : 'API unavailable'))
      .catch(() => setApiStatus('API unavailable — start the backend on port 8000'))
  }, [])

  return (
    <main className="page">
      <section className="welcome-card" aria-labelledby="page-title">
        <div className="brand-mark" aria-hidden="true">LL</div>
        <p className="eyebrow">Legal guidance for India</p>
        <h1 id="page-title">Legal Lens</h1>
        <p className="intro">Clear, practical information to help you understand your next steps.</p>
        <div className="connection" role="status">
          <span className={apiStatus === 'API connected' ? 'status-dot online' : 'status-dot'} />
          {apiStatus}
        </div>
        <p className="disclaimer">General information only. This is not legal advice.</p>
      </section>
    </main>
  )
}
