# Architecture

FastAPI serves the ResearchMind workspace, authentication, the research API, the assistant API and an administration view. The research UI is preserved and links to the assistant. Browser requests use same-origin session cookies and CSRF tokens for mutations.

| Component | Responsibilities |
|---|---|
| Account and policy | PBKDF2 credentials, versioned sessions, signed-in owner context, role checks, expiring invitation digests and persistent public rate limits |
| Research | Dependency-aware planning, search, evidence collection, retrieval, writing, heuristic claims and citation checks, revision and exports |
| Assistant | Bounded text context, NDJSON streaming, cancellation, saved and temporary threads, search, branching, revision-checked writes and export |
| Personal memory | Deduplicated user-entered notes and opt-in lexical matching. Temporary conversations never load personal memory |
| Dataset profiler | Temporary upload processing, bounded CSV and XLSX parsing, descriptive statistics and browser downloads |
| Model providers | Per-run research gateway and assistant streaming router. MongoDB admission counters limit shared calls and count returned token usage. Personal OpenRouter keys use server-side, owner-bound encryption |
| Storage | SQLite locally. MongoDB public accounts, sessions, conversations, reports, preferences, invite digests and quotas |
| Local MCP | Stdio-only research history, retrieval and evidence tools |

Public account creation consumes its invitation and inserts the user in the same capacity transaction. Account deletion removes owned sessions, reports and conversations and clears personal quotas in a transaction. Personal memory is part of the owner’s account document. MongoDB conversation creation updates the owner row in the same transaction so that concurrent deletion and creation cannot leave orphaned data. Existing conversation updates require the owner and expected revision and never upsert. Usage totals stay aggregated after account deletion.

Streaming models are selected by availability, explicit selection and cooldown. Automatic fallback can try another configured adapter before text is emitted. Requests only include text. The assistant has no external tools, and memory notes are treated as data. Offline demonstration research uses labeled synthetic evidence. Provider output and evidence are untrusted.
