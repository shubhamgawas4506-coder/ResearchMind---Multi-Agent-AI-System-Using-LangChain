EVIDENCE = [
    {
        "id": "S1",
        "title": "Machine learning",
        "content": (
            "Machine learning models identify statistical "
            "patterns from training data and generalize "
            "to previously unseen examples."
        )
    },
    {
        "id": "S2",
        "title": "Database indexing",
        "content": (
            "Database indexes improve query performance "
            "by reducing the number of records scanned."
        )
    },
    {
        "id": "S3",
        "title": "Solar energy",
        "content": (
            "Photovoltaic solar panels convert sunlight "
            "into electrical energy using semiconductor cells."
        )
    },
    {
        "id": "S4",
        "title": "Computer networks",
        "content": (
            "TCP provides reliable ordered delivery "
            "of data across computer networks."
        )
    },
    {
        "id": "S5",
        "title": "Python programming",
        "content": (
            "Python supports object oriented programming "
            "and automatic memory management."
        )
    },
    {
        "id": "S6",
        "title": "Research experiment",
        "content": (
            "The synthetic experiment included 200 samples "
            "and achieved 85 percent classification accuracy."
        )
    },
    {
        "id": "S7",
        "title": "Cybersecurity",
        "content": (
            "Multi factor authentication reduces unauthorized "
            "account access by requiring additional credentials."
        )
    },
    {
        "id": "S8",
        "title": "Distributed systems",
        "content": (
            "Distributed systems coordinate multiple computers "
            "to execute workloads and share resources."
        )
    }
]

RETRIEVAL_CASES = [
    ("statistical patterns training data", "S1"),
    ("database query indexes", "S2"),
    ("photovoltaic sunlight electricity", "S3"),
    ("TCP reliable ordered delivery", "S4"),
    ("Python automatic memory management", "S5"),
    ("experiment samples classification accuracy", "S6"),
    ("multi factor authentication credentials", "S7"),
    ("distributed computers share resources", "S8"),
    ("generalize unseen examples", "S1"),
    ("reducing records scanned", "S2"),
    ("semiconductor solar cells", "S3"),
    ("unauthorized account access", "S7")
]

CITATION_CASES = [
    ("Valid research finding [S1].", True),
    ("Valid research finding [S2].", True),
    ("Valid research finding [S1, S2].", True),
    ("Multiple sources [S3] and [S4].", True),
    ("Unknown research source [S99].", False),
    ("Mixed references [S1, S99].", False),
    ("Research finding without citations.", False),
    ("", False)
]
