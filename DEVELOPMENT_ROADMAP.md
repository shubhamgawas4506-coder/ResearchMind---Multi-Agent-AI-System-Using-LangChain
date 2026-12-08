# ResearchMind 3.0 development roadmap

ResearchMind brings private conversations, evidence-based research and personal knowledge into one workspace. Releases must run on free infrastructure with explicit limits and preserve users’ existing reports and accounts.

| Phase | Current scope | Remaining acceptance work |
|---|---|---|
| 0. Repository audit | Audit of `a54f6a3`, baseline, upgrade branch and repository trackers | Verify branch CI and build artifacts |
| 1. Public platform | Invitation-only registration, transaction-backed capacity, session versioning, account export and deletion, role checks | Hosted staging and operator review before enabling registration or deletion |
| 2. Model gateway | Groq, zero-price OpenRouter and local Ollama text streaming adapters. Shared provider budgets and optional encrypted OpenRouter personal keys | More BYOK providers, granular token budgets, model capability checks, provider smoke tests and broader gateway integration |
| 3. Assistant | Persistent and temporary threads, searchable history, stream and stop, rename, archive, delete, edit, regenerate, branch and export | Attachments, task routing, richer rendering, voice and follow-up suggestions |
| 4. Personal memory | User-authored notes, enable and disable, deduplication, lexical relevance, export and account deletion | Semantic retrieval, conversation summaries and project-level controls |
| 5. Deep research | Existing quick, deep, academic and document research, evidence retrieval and exports. Claim review now traces citations to retrieved excerpts | Contradiction review, durable recovery and additional research modes |
| 6. Career agent | Design scope | Editable per-account preferences, source discovery, resume matching and application tracking. Automation requires platform support and explicit authorization |
| 7. Documents | Existing PDF and pasted-text research | Private document library, previews, additional formats, OCR and extraction provenance |
| 8. Data analysis | Bounded CSV and XLSX profiling, previews, descriptive stats, correlations, histograms, JSON and a local notebook | Conversational analysis, data cleaning controls, time-series methods and report formatting |
| 9. Knowledge library | Design scope | Searchable folders, collections, tags, imports, exports and owner-scoped retrieval |
| 10. Creative studio | Design scope | Verify license, privacy and cost for each optional integration. Start with deterministic document and diagram exports |
| 11. Coding workspace | Design scope | Read-only repository analysis, code context, defensive review and reviewable patch proposals |
| 12. Workflow builder | Design scope | Bounded acyclic workflow execution, visual editing, history, cancellation and approvals |
| 13. Integrations | Existing local stdio MCP | Per-user authorization, encrypted credentials, revocation and audit records |
| 14. Scheduled tasks | Design scope | Durable leases, timezone handling, deduplication, bounded retries and notification after evaluating free scheduling |
| 15. Administration | Role-gated overview, invitation issuance, research counts and provider attempts plus reported tokens | Audit timeline, usage alerts, incident tooling and production monitoring |

Deliver each phase through the normal UI and API entry points. Use migrations compatible with existing data and enabled-flag tests on disposable databases. See [Progress](PROGRESS.md) for verification and [Deployment](docs/DEPLOYMENT.md) for release gates.
