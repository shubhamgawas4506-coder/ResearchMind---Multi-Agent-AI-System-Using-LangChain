from researchmind.verification.citations import verify_citations
from researchmind.verification.quality import assess_quality
from researchmind.rag.retrieval import HybridRetriever


class ResearchTools:

    def __init__(self, memory):
        self.memory = memory

    def search_history(self, query):

        if not query.strip() or len(query) > 500:
            raise ValueError("Invalid search query")

        return self.memory.search(
            query, owner="local", limit=20
        )

    def get_report(self, run_id):

        if not run_id or len(run_id) > 100:
            raise ValueError("Invalid run ID")

        result = self.memory.get(
            run_id, owner="local"
        )

        if result is None:
            return {"found": False}

        return {
            "found": True,
            "topic": result.get("topic"),
            "report": result.get("report"),
            "demo": result.get("demo", False),
            "quality": result.get("quality"),
            "factually_verified": False
        }

    @staticmethod
    def validate_input(text, evidence):

        if len(text) > 50000:
            raise ValueError("Text limit exceeded")

        if len(evidence) > 100:
            raise ValueError("Evidence limit exceeded")

        for item in evidence:

            if not isinstance(item, dict):
                raise ValueError("Invalid evidence")

            if len(str(item)) > 20000:
                raise ValueError("Evidence item too large")

    def check_citations(self, report, evidence):

        self.validate_input(report, evidence)

        return verify_citations(report, evidence)

    def assess_report(self, report, evidence):

        self.validate_input(report, evidence)

        return assess_quality(report, evidence)

    def retrieve_evidence(self, query, evidence):

        self.validate_input(query, evidence)

        return HybridRetriever().fit(
            evidence
        ).search(query, limit=5)
