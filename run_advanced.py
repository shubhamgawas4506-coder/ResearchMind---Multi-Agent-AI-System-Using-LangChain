import argparse
import asyncio
import json
from pathlib import Path

from researchmind.providers.groq_provider import GroqProvider
from researchmind.gateway.router import ModelGateway
from researchmind.providers.ollama_provider import OllamaProvider
from researchmind.memory.factory import create_memory
from researchmind.providers.search_provider import SearchProvider
from researchmind.providers.academic import (
    ArxivProvider,
    CrossrefProvider
)

from researchmind.research.autonomous import AutonomousResearchWorkflow
from researchmind.research.review import local_review


async def main(args):

    import os
    from dotenv import load_dotenv

    load_dotenv()

    if os.getenv("RESEARCH_LIVE_ENABLED") != "1":
        print("Live research is disabled.")
        return 2

    if os.getenv("RESEARCH_PUBLIC_ACCESS") == "1":
        print("CLI research is restricted to local use.")
        return 2


    providers = {}

    if args.mode in {"quick", "deep"}:
        providers["tavily"] = SearchProvider()

    if args.mode in {"deep", "academic"}:
        providers["arxiv"] = ArxivProvider()
        providers["crossref"] = CrossrefProvider()

    embedder = None

    if args.embedding_model:

        from researchmind.rag.embeddings import LocalEmbedder

        embedder = LocalEmbedder(args.embedding_model)

    model_providers = {}

    if args.provider == "ollama":
        model_providers["ollama"] = OllamaProvider(
            args.ollama_model
        )
    else:
        model_providers["groq"] = GroqProvider()

        if args.enable_fallback:
            model_providers["ollama"] = OllamaProvider(
                args.ollama_model
            )

    gateway = ModelGateway(
        model_providers,
        primary=args.provider,
        max_attempts=args.max_calls * 2
    )

    workflow = AutonomousResearchWorkflow(
        gateway,
        providers,
        mode=args.mode,
        documents=args.document,
        embedder=embedder,
        max_calls=args.max_calls,
        max_revisions=args.max_revisions
    )

    state = await workflow.run(args.topic)

    sources = state.output("collector") or []
    context = state.output("retriever") or []
    report = state.output("writer")
    feedback = state.output("critic")
    final = state.output("reviser") or {}
    quality = final.get("quality", {})

    if final.get("report"):
        report = final["report"]

    if final.get("changed"):
        feedback = (
            "Review of original draft:\n" +
            (feedback or "Unavailable") +
            "\n\nThe revised report has not been "
            "independently fact-checked."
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

    complete = bool(
        report and feedback and final
        and not degraded
        and not quality.get("needs_revision", True)
    )

    print("\n=== RESEARCH EXECUTION ===")

    for name, result in state.results.items():
        print(
            name.upper(),
            result.status.value,
            f"{result.duration:.2f}s"
        )

    structural = local_review(
        report or "",
        context
    ).replace(
        "AI critic unavailable. Semantic verification not performed.",
        "Structural checks only; not factual verification."
    )

    output = Path("research_outputs")
    output.mkdir(exist_ok=True)

    payload = {
        "run_id": state.run_id,
        "topic": args.topic,
        "mode": args.mode,
        "complete": complete,
        "sources": sources,
        "context": context,
        "report": report,
        "feedback": feedback,
        "structural_review": structural,
        "quality": quality,
        "revision": final,
        "factually_verified": False,
        "gateway": gateway.statistics(),
        "events": state.events
    }

    json_path = output / f"{state.run_id}.json"

    json_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8"
    )

    references = []

    for source in sources:

        location = source.get("url") or (
            f"Local document, page {source.get('page', '?')}"
        )

        references.append(
            f"- [{source['id']}] {source['title']} - {location}"
        )

    warning = (
        "" if complete
        else "WARNING: INCOMPLETE OR DEGRADED RESEARCH.\n\n"
    )

    markdown = (
        warning +
        f"# {args.topic}\n\n" +
        (report or "Report generation failed.") +
        "\n\n## References\n\n" +
        "\n".join(references) +
        "\n\n## Critic review\n\n" +
        (feedback or "AI review unavailable.") +
        "\n\n## Structural checks\n\n" +
        structural
    )

    report_path = output / f"{state.run_id}.md"

    report_path.write_text(markdown, encoding="utf-8")

    if not args.no_memory:

        memory = None

        try:

            memory = create_memory()
            memory.save(payload)

            print("Research memory: SAVED")

        except Exception as exc:

            print(
                "Research memory: FAILED",
                type(exc).__name__
            )

        finally:

            if memory is not None and hasattr(memory, "close"):
                memory.close()

    print("\nSources:", len(sources))
    print("Selected context chunks:", len(context))
    print("Report:", report_path)
    print("Execution data:", json_path)

    return 0 if complete else 2


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument("topic")

    parser.add_argument(
        "--mode",
        choices=["quick", "deep", "academic", "document"],
        default="quick"
    )

    parser.add_argument(
        "--document",
        action="append",
        default=[]
    )

    parser.add_argument("--embedding-model")
    parser.add_argument(
        "--provider",
        choices=["groq", "ollama"],
        default="groq"
    )
    parser.add_argument(
        "--ollama-model",
        default="qwen2.5:3b"
    )
    parser.add_argument(
        "--enable-fallback",
        action="store_true"
    )
    parser.add_argument(
        "--no-memory",
        action="store_true"
    )
    parser.add_argument(
        "--max-calls",
        type=int,
        choices=range(3, 7),
        default=5
    )
    parser.add_argument(
        "--max-revisions",
        type=int,
        choices=[0, 1, 2],
        default=1
    )

    raise SystemExit(
        asyncio.run(main(parser.parse_args()))
    )
