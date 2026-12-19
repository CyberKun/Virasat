"""Re-run the public example through the real local pipeline for a demo."""
from pathlib import Path
import logging
import tempfile
import time
from importlib.metadata import version

import core
import argparse
from agents.ollama_local import settings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--detailed", action="store_true", help="Check up to three distinct steps")
    args = parser.parse_args()
    cfg = settings()
    log = logging.getLogger("agents.strands_provider")
    log.setLevel(logging.INFO)
    log.addHandler(logging.StreamHandler())
    print(f"Strands Agents SDK {version('strands-agents')} | Ollama {cfg['model_id']} | local", flush=True)
    print("Transcribing the bundled pasta clip and selecting cooking moments...", flush=True)
    start = time.monotonic()
    with tempfile.TemporaryDirectory() as workdir:
        result = core.analyze(core.ROOT / "web/public/laura-pasta-75.webm", Path(workdir),
                              mode="detailed" if args.detailed else "quick")
    print(f"{len(result['steps'])} notes | {time.monotonic() - start:.2f} seconds | {result['draft']}")
    for step in result["steps"]:
        if any(ev["source"] == "visual" for ev in step["evidence"]):
            for ev in step["evidence"]:
                print(f"{ev['source']:7} {ev['at']:.2f}s  {ev['text']}")
    if result["draft"] == "matched":
        return 0
    print("No visual match confirmed in this run. The saved example was not used.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
