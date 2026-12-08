# ResearchMind 3.0 progress

## 8 December 2026

- GitHub `main` matched the supplied baseline at `a54f6a3`. The upgrade uses `researchmind-3-upgrade`.
- The original suite passed **245 tests** on a fresh Python 3.12 environment. MongoDB compatibility tests in that baseline primarily use mongomock.
- Read-only checks of the hosted service reached the sign-in page, returned HTTP 200 for `/api/health`, and returned HTTP 401 for signed-out history. The live health response showed `live_enabled: true` while the committed Render Blueprint default is `0`. The deployed SHA, account settings and provider billing settings need dashboard verification.
- Local MongoDB 7.0.22 replica-set tests exercise the enabled registration, atomic capacity and account deletion routes. CI has a reproducible replica-set step using an isolated MongoDB container.
- The offline test suite passed 258 tests. The five replica-set tests run separately when a disposable MongoDB instance is available. Dependency checks, Python compilation and JavaScript syntax checks passed.
- Chromium smoke tests at 1366 px and 390 px checked registration, navigation, streaming with a controlled provider, Markdown rendering, memory settings, temporary sessions, CSV profiling and notebook download. The mobile check caught a navigation link hidden in the research sidebar. The link now lives in the visible workspace header.
- The upgrade introduced an administrator-only overview and single-use invitations, session versioning and credential-safe error responses. It adds shared provider usage limits and a private assistant with user-controlled personal memory.

## Audit findings

| Area | Finding and disposition |
|---|---|
| Authentication | Login could verify an old password before a password change and issue a new session afterward. Session versions now connect credential verification to issuance and revocation. Existing session rows with no version remain valid until normal expiration or revocation. |
| Registration | The open public route could fall back to non-atomic capacity enforcement, and the UI offered registration while disabled. Both public flags and a valid invitation are now required. |
| Research execution | JSON and NDJSON entry points share processing, with the streaming entry point invoking the existing route handler. Some checks run twice. The underlying workflow retains its original modes and bounded evidence collection. |
| Model usage | Research used a per-run gateway with only its selected provider. Shared limits now apply at individual provider attempts, and assistant auto routing is separate from research. Failed attempts count against reservation limits. |
| Web workspace | Legacy research UI has sequential DOM enhancement scripts and a large CSS cascade. The assistant is linked from the same authenticated workspace and reuses the Markdown renderer without refactoring existing screens. |
| Deployment | The old container included Streamlit, tests and build-heavy legacy dependencies used outside the FastAPI product. The container installs the FastAPI runtime requirements separately. |
| MCP | The existing server is local stdio, using local research storage. Hosted connector authorization is pending. |
| Quality and cost | Evidence coverage measures citation links and textual support heuristically. Live provider capacity, end-user terms and availability are operator release checks. |

## Release status

The upgrade is an alpha candidate. Render production changes and registration activation require staging verification against an isolated database and confirmation of the ₹0 provider account configuration.
