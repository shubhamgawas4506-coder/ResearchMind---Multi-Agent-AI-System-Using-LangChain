import json
import os

from researchmind.gateway.router import ModelGateway
from researchmind.gateway.health import SHARED_PROVIDER_HEALTH
from researchmind.providers.groq_provider import GroqProvider
from researchmind.providers.openrouter import OpenRouterProvider
from researchmind.providers.gemini import create_gemini_provider
from researchmind.providers.ollama_provider import OllamaProvider
from researchmind.providers.search_provider import SearchProvider
from researchmind.providers.academic import (
    ArxivProvider, CrossrefProvider
)
from researchmind.research.autonomous import (
    AutonomousResearchWorkflow
)
from researchmind.verification.trace import claim_trace



class DemoLLM:

    async def generate(self, system, prompt):

        if "research planner" in system:
            return '["synthetic demonstration evidence"]'

        if "research writer" in system or "report editor" in system:

            data = json.loads(prompt)
            evidence = data["evidence"][0]

            content = evidence.get("content", "").strip()
            content = content[:500].rstrip(".")

            return f"{content} [{evidence['id']}]."

        return "Synthetic execution review completed."


class DemoSearch:

    async def search(self, query, limit=4):

        return [{
            "title": "Synthetic demonstration evidence",
            "url": "https://example.com/demo",
            "content": (
                "Machine learning models use training data "
                "to identify statistical patterns."
            )
        }]


def create_workflow(options):

    demo = options.demo
    admission = getattr(options, "provider_admission", None)
    providers = {}

    if demo:

        model = DemoLLM()

        providers = {
            name: DemoSearch()
            for name in ["tavily", "arxiv", "crossref"]
        }

    else:

        if options.provider == "ollama":
            model = OllamaProvider()
        else:
            model = GroqProvider(admission=admission)

        if options.mode in {"quick", "deep"}:

            providers["tavily"] = SearchProvider(admission=admission)

        if options.mode in {"deep", "academic"}:

            providers["arxiv"] = ArxivProvider()
            providers["crossref"] = CrossrefProvider()

    model_providers = {options.provider: model}

    if (
        not demo
        and options.provider == "groq"
        and options.mode != "document"
        and os.getenv("RESEARCH_GEMINI_RESEARCH_FALLBACK") == "1"
    ):
        gemini = create_gemini_provider(admission)
        if gemini is not None:
            model_providers["gemini"] = gemini

    if (
        not demo
        and options.provider == "groq"
        and os.getenv("RESEARCH_OPENROUTER_ENABLED") == "1"
        and os.getenv("RESEARCH_OPENROUTER_RESEARCH_FALLBACK") == "1"
        and os.getenv("OPENROUTER_API_KEY")
        and (
            admission is None
            or os.getenv("RESEARCH_SHARED_FREE_KEYS_CONFIRMED") == "1"
        )
    ):
        model_providers["openrouter"] = OpenRouterProvider(
            os.environ["OPENROUTER_API_KEY"],
            admission
        )

    gateway = ModelGateway(
        model_providers,
        primary=options.provider,
        max_attempts=options.max_calls,
        health=None if demo else SHARED_PROVIDER_HEALTH
    )

    workflow = AutonomousResearchWorkflow(
        gateway,
        providers,
        mode=options.mode,
        documents=getattr(options, "documents", []),
        max_calls=options.max_calls,
        max_revisions=options.max_revisions
    )

    return workflow, gateway


async def execute_research(options):

    workflow, gateway = create_workflow(options)

    state = await workflow.run(options.topic)

    final = state.output("reviser") or {}
    quality = final.get("quality", {})

    report = (
        final.get("report")
        or state.output("writer")
    )

    degraded = any(
        event["event"] in {
            "critic_degraded",
            "provider_degraded",
            "document_empty",
            "revision_degraded",
            "revision_budget_exhausted"
        }
        for event in state.events
    )

    feedback = state.output("critic")
    context = state.output("retriever") or []

    if final.get("changed"):

        feedback = (
            "Review of original draft:\n" +
            (feedback or "Unavailable") +
            "\n\nRevised report has not been independently fact-checked."
        )

    return {
        "run_id": state.run_id,
        "topic": options.topic,
        "mode": options.mode,
        "demo": options.demo,
        "complete": bool(
            report and final and not degraded
            and not quality.get("needs_revision", True)
        ),
        "report": report,
        "sources": state.output("collector") or [],
        "context": context,
        "claim_review": claim_trace(quality.get("claims", {}).get("findings", []), context),
        "feedback": feedback,
        "quality": quality,
        "revision": final,
        "gateway": gateway.statistics(),
        "events": state.events,
        "factually_verified": False
    }
