import json

from researchmind.gateway.router import ModelGateway
from researchmind.providers.groq_provider import GroqProvider
from researchmind.providers.ollama_provider import OllamaProvider
from researchmind.providers.academic import (
    ArxivProvider, CrossrefProvider
)
from researchmind.research.autonomous import (
    AutonomousResearchWorkflow
)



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
            model = GroqProvider()

        if options.mode in {"quick", "deep"}:

            from researchmind.providers import search_provider

            import inspect

            classes = [
                cls for _, cls in inspect.getmembers(
                    search_provider, inspect.isclass
                )
                if cls.__module__ == search_provider.__name__
                and inspect.iscoroutinefunction(
                    getattr(cls, "search", None)
                )
            ]

            if len(classes) != 1:
                raise RuntimeError("Search provider unavailable")

            providers["tavily"] = classes[0]()

        if options.mode in {"deep", "academic"}:

            providers["arxiv"] = ArxivProvider()
            providers["crossref"] = CrossrefProvider()

    gateway = ModelGateway(
        {options.provider: model},
        primary=options.provider,
        max_attempts=options.max_calls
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
        "context": state.output("retriever") or [],
        "feedback": feedback,
        "quality": quality,
        "revision": final,
        "gateway": gateway.statistics(),
        "events": state.events,
        "factually_verified": False
    }
