# Changelog

## 3.0.0 alpha 1

- Enforced invitation-only public registration through the existing transactional capacity guard.
- Invalidated stale sessions using per-account versions and protected request validation errors from reflecting submitted secrets.
- Added role-gated administration for account counts, single-use invitations and shared usage summaries.
- Added optional streaming assistant with local Ollama, Groq and zero-price OpenRouter adapters.
- Added private conversations, temporary chat, user-authored memory, search, branching, lifecycle controls and export.
- Added MongoDB integration coverage to CI and separated the production API’s dependencies from local and test dependencies.

## 2.0 baseline · a54f6a3

Multi-agent research, document research, evidence and citation checks, exports, local MCP, MongoDB-backed user data, session management and guarded account and quota transactions.
