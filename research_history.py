import argparse
import json

from pathlib import Path
from dotenv import load_dotenv
from researchmind.memory.factory import create_memory


def main():

    load_dotenv(Path(__file__).parent / ".env")

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "action",
        choices=["list", "search", "get", "delete"]
    )

    parser.add_argument("value", nargs="?")
    parser.add_argument("--confirm", action="store_true")

    args = parser.parse_args()

    if args.action != "list" and not args.value:
        parser.error("A search term or run ID is required")

    if args.action == "delete" and not args.confirm:
        parser.error("Deletion requires --confirm")

    memory = create_memory()

    try:

        if args.action == "list":
            result = memory.history()

        elif args.action == "search":
            result = memory.search(args.value)

        elif args.action == "get":
            result = memory.get(args.value)

        else:
            result = {
                "deleted": memory.delete(args.value)
            }

        print(json.dumps(
            result,
            indent=2,
            ensure_ascii=False,
            default=str
        ))

    finally:

        if hasattr(memory, "close"):
            memory.close()


if __name__ == "__main__":
    main()
