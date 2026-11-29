# ResearchMind

Autonomous Multi-Agent AI Research Platform.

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

## Technology Stack

Python, FastAPI, LangChain, Groq, MongoDB,
SQLite, JavaScript, HTML, CSS, Docker,
Pytest and Model Context Protocol.

## Architecture

    Web Interface
        |
    FastAPI and Authentication
        |
    Research Orchestrator
        |
    Planner -> Evidence Collector -> Retrieval
        |
    Writer -> Critic and Verifier -> Reviser
        |
    Research Memory and Report Exports

## Local Development

Requires Python 3.12.

Install dependencies from requirements.txt.

Configure environment variables using .env.example
as a reference. Never overwrite an existing .env file.

Start the application:

    python -m uvicorn researchmind.api.main:app --host 127.0.0.1 --port 8000

Open http://127.0.0.1:8000.

## Verification

- 208 automated tests passed during development
- MongoDB Atlas connectivity verified
- Cloud persistence verified
- Concurrent quota enforcement verified
- Cross-user isolation verified
- Authentication and CSRF protection verified
- Authenticated streaming verified
- Unauthorized live execution prevented

## Limitations

Citation assessment is heuristic and does not guarantee
factual correctness. Generated research requires review.

External providers impose usage limits.

Hosted deployment and final live validation remain pending.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Deployment](docs/DEPLOYMENT.md)
- [Security](SECURITY.md)
