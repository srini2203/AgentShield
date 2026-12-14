"""CLI entry point for indexing AgentShield knowledge documents."""

from __future__ import annotations

import argparse
import json

from dotenv import load_dotenv

from app.rag.pipeline import ingest_directory


def main() -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(
        description="Ingest PDF, Markdown, and TXT files into AgentShield RAG."
    )
    parser.add_argument(
        "--source",
        default="knowledge_base",
        help="Directory containing knowledge documents.",
    )
    args = parser.parse_args()

    result = ingest_directory(args.source)
    print(json.dumps(result, indent=2))

    return 1 if result["documents_failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
