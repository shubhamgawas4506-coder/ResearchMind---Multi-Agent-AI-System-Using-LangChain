# Architecture

ResearchMind uses a dependency-aware agent orchestration
system with asynchronous execution and bounded retries.

## Components

- Research planner
- Evidence collector
- Retrieval engine
- Research writer
- Critic
- Citation and claim verifier
- Report reviser
- Model gateway
- Persistent research memory
- Report exporter
- Local MCP server

## Persistence

SQLite supports local development.

MongoDB supports persistent accounts, sessions,
research reports and daily execution quotas.

## Execution

Research execution is bounded by model call budgets,
timeouts, revision limits and concurrency controls.

## Verification

Citation checks and evidence assessments are heuristic.
They are not independent factual verification.
