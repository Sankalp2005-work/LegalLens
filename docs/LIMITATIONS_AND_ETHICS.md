# Legal Lens: Limitations and Ethics

Legal Lens is a student demonstration that explains selected Indian legal procedures in plain language. It is not a law firm, legal-aid provider or substitute for advice from a qualified advocate. The interface repeats this disclaimer because a clear answer can still be incomplete or wrong for a person's facts.

## Coverage and accuracy

The curated knowledge base covers only a small set of topics. A low-confidence question may receive a mock response or an AI-generated response, both of which can be incomplete or inaccurate. A high-confidence match can also be wrong: similarity ranking is a search aid, not a legal review. State rules, court procedures, agency portals, fees, deadlines and laws change. Each topic has sources and a verification month, but that date does not guarantee the information is still current. Users should check the cited official source and consult an advocate before acting, especially when a deadline, arrest, safety risk, large financial loss or court matter is involved.

Legal Lens does not predict case outcomes or determine whether a person is legally entitled to a result. It does not represent users, file complaints, contact police or government offices, or review original documents. Do not rely on it for emergency instructions; contact emergency services or a qualified lawyer/legal-aid provider directly.

## Privacy and data handling

Search history is kept in the browser's `localStorage` on the device and can be removed from the history panel. It is not synchronized to an account because Legal Lens has no account system. Anyone who can use the same browser profile may be able to see that history. Users should avoid entering names, phone numbers, addresses, case numbers or other identifying details.

The backend writes submitted questions and feedback to local log files for demo tuning. Common email addresses, Indian mobile numbers and Aadhaar-like number sequences are redacted before logging, but this pattern-based cleanup is not guaranteed to remove every identifier. Do not submit confidential, privileged, financial or highly sensitive information. Log files may be lost when a free hosting service restarts or redeploys; the demo does not promise durable storage or a retention schedule.

If the optional Anthropic provider is enabled, low-confidence legal questions may be sent from the backend to that provider for a response. The API key stays server-side, but users should not include personal or confidential details. In mock mode, the app returns a canned answer and makes no model request.

## Responsible use

The app labels curated and AI-generated responses separately, shows source links where available, and uses conservative fallback behavior when it cannot match a topic. These measures reduce confusion but do not eliminate error. The project should be presented as a prototype, not as a production legal service. Before broader use, it needs regular legal review, stronger privacy controls, tested deletion and retention policies, monitoring for harmful failure modes, and an accessible way to reach human legal assistance.
