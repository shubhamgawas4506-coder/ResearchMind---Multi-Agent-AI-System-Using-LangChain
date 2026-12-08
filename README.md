# ResearchMind

ResearchMind is a personal AI workspace for conversations and multi-agent research.

ResearchMind combines intelligent research orchestration,
multi-source evidence collection, retrieval-augmented generation,
document intelligence and structured report generation.

## Features

- Autonomous multi-agent orchestration
- Quick, deep, academic and document research
- Groq and optional Ollama integration
- Tavily, arXiv and Crossref research providers
- Retrieval-augmented generation
- PDF document intelligence
- Citation and claim assessment
- Autonomous report revision
- Model routing and execution budgets
- MongoDB Atlas and SQLite persistence
- Secure authentication and session management
- Real-time research streaming
- MCP integration
- Research history and analytics
- PDF, DOCX, Markdown and JSON exports
- Offline demonstration mode
- Private streamed conversations and user-managed memory on the 3.0 upgrade branch

## Technology Stack

Python, FastAPI, LangChain, Groq, MongoDB,
SQLite, JavaScript, HTML, CSS, Docker,
Pytest and Model Context Protocol.

## Local Development

Requires Python 3.12.

Install dependencies from requirements.txt.

Configure environment variables using .env.example
as a reference. Never overwrite an existing .env file.

Start the application:

    python -m uvicorn researchmind.api.main:app --host 127.0.0.1 --port 8000

Open http://127.0.0.1:8000.

## Verification

The baseline at `a54f6a3` passed 245 automated tests on Python 3.12.
CI runs offline tests and an integration suite against a disposable MongoDB replica set.
See [Progress](PROGRESS.md) for upgrade validation and live deployment status.

## Limitations

Citation assessment is heuristic and does not guarantee
factual correctness. Generated research requires review.

External providers impose usage limits.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Deployment](docs/DEPLOYMENT.md)
- [Security](SECURITY.md)
- [Roadmap](DEVELOPMENT_ROADMAP.md)
- [Progress](PROGRESS.md)
- [Changelog](CHANGELOG.md)
- [Known limitations](KNOWN_LIMITATIONS.md)
