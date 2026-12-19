"""Explicit, opt-in download of a faster-whisper model for local use.

The pipeline never downloads anything. Run this once, by hand, to fetch a
CTranslate2 Whisper model from Hugging Face into media/models/:

    media\\.venv\\Scripts\\python.exe -m media.setup_model --yes            # small, ~0.5 GB
    media\\.venv\\Scripts\\python.exe -m media.setup_model --yes --size base

The download is a free public file from huggingface.co (no account, no
token, no charge). It uses network bandwidth and disk space only. The model
then runs entirely offline on the CPU.
"""
import argparse
from pathlib import Path

REPOS = {
    "tiny": "Systran/faster-whisper-tiny",      # ~75 MB, plumbing checks only
    "base": "Systran/faster-whisper-base",      # ~145 MB, weak for Hindi
    "small": "Systran/faster-whisper-small",    # ~480 MB, recommended on 8 GB RAM
    "medium": "Systran/faster-whisper-medium",  # ~1.5 GB, better Hindi, much slower on CPU
}
MODELS = Path(__file__).resolve().parent / "models"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--size", choices=REPOS, default="small")
    ap.add_argument("--yes", action="store_true", help="confirm the download")
    args = ap.parse_args()
    target = MODELS / f"faster-whisper-{args.size}"
    if (target / "model.bin").is_file():
        print(f"Already present: {target}")
        return
    if not args.yes:
        raise SystemExit(f"Would download {REPOS[args.size]} to {target}. Re-run with --yes.")
    from huggingface_hub import snapshot_download
    snapshot_download(REPOS[args.size], local_dir=target,
                      allow_patterns=["config.json", "model.bin", "tokenizer.json",
                                      "vocabulary.*", "preprocessor_config.json"])
    print(f"Saved to {target}")
    if args.size != "small":
        print(f"Set VIRASAT_WHISPER_MODEL={target} to use it.")


if __name__ == "__main__":
    main()
