import asyncio
import argparse
import json
import sys

from pathlib import Path
from researchmind.research.review import local_review

from researchmind.providers.groq_provider import GroqProvider
from researchmind.providers.search_provider import SearchProvider
from researchmind.research.workflow import ResearchWorkflow


async def main(topic):

    import os
    from dotenv import load_dotenv

    load_dotenv()

    if os.getenv("RESEARCH_LIVE_ENABLED") != "1":
        print("Live research is disabled.")
        return 2

    if os.getenv("RESEARCH_PUBLIC_ACCESS") == "1":
        print("CLI research is restricted to local use.")
        return 2


    workflow = ResearchWorkflow(
        GroqProvider(),
        SearchProvider()
    )

    state = await workflow.run(topic)

    print("\n=== RESEARCH EXECUTION ===")

    for name, result in state.results.items():

        print(
            f"{name.upper()}: "
            f"{result.status.value.upper()} | "
            f"{result.duration:.2f}s"
        )

        if result.error:
            print("Error:", result.error)

    sources = state.output("collector") or []
    report = state.output("writer")
    feedback = state.output("critic")

    print("\nSources collected:", len(sources))

    for source in sources:
        print(f"[{source['id']}] {source['title']}")
        print(source["url"])

    degraded = any(
        event["event"] == "critic_degraded"
        for event in state.events
    )

    complete = bool(report and feedback and not degraded)

    if not report:
        report = "Report generation failed."

    if not feedback:
        feedback = "AI review unavailable. Report remains unverified."

    if not complete:
        report = (
            "WARNING: INCOMPLETE OR DEGRADED RESEARCH.\n\n"
            + report
        )

    structural_review = local_review(
        report, sources
    ).replace(
        "AI critic unavailable. Semantic verification not performed.",
        "Structural checks only. Semantic verification is separate."
    )

    if not degraded:
        feedback += "\n\n" + structural_review

    output = Path("research_outputs")
    output.mkdir(exist_ok=True)

    report_path = output / f"{state.run_id}.md"

    references = "\n".join(
        f"- [{source['id']}] {source['title']}: {source['url']}"
        for source in sources
    )

    report_path.write_text(
        f"# {topic}\n\n{report}\n\n"
        f"## References\n\n{references}\n\n"
        f"## Critic feedback\n\n{feedback}",
        encoding="utf-8"
    )

    event_path = output / f"{state.run_id}.json"

    event_path.write_text(
        json.dumps(state.events, indent=2),
        encoding="utf-8"
    )

    print("\n=== REPORT ===")
    print(report)

    print("\n=== CRITIC FEEDBACK ===")
    print(feedback)

    print("\nReport saved:", report_path)
    print("Events saved:", event_path)
    if complete:
        print("RESEARCH WORKFLOW COMPLETED")
        return 0

    print("PARTIAL OR DEGRADED RESEARCH SAVED")
    return 2


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument("topic")

    args = parser.parse_args()

    sys.exit(asyncio.run(main(args.topic)))
