"""CLI quick-test entry point for SI Strategic Intelligence."""

from __future__ import annotations

import os
from pathlib import Path

from si_core import agent, storage

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).parent / ".env")
except ImportError:
    pass


def main() -> None:
    storage.init_db()
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your_gemini_api_key_here":
        raise RuntimeError("Gemini API key missing in .env!")

    result = agent.process_command(
        prompt="Explain what a personal AI agent is in 3 simple points.",
        api_key=api_key,
        session_id="cli-test",
    )
    if result.get("status") == "success":
        print(f"[SI | {result.get('model')}]\n{result.get('response')}")
    else:
        raise RuntimeError(f"SI failed: {result.get('error')} | {result.get('technical_details')}")


if __name__ == "__main__":
    main()
