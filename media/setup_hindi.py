"""Install pinned, data-only Hindi CTC weights for offline recognition."""
import argparse
import shutil
import tempfile
from urllib.request import urlopen

from .indic import DIRECTORY, FILES, verify

SOURCE = "https://huggingface.co/pronoobie/indic_conformer_hi_float16_onnx_256_vocab/resolve/ece56980b294d95be30a23d3fd3fc374cbe5d3e0/"


def install():
    DIRECTORY.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=DIRECTORY) as tmp:
        for name, (remote, digest) in FILES.items():
            target = DIRECTORY / name
            if target.is_file():
                try:
                    verify(target, digest)
                    continue
                except RuntimeError:
                    pass
            staged = Path(tmp) / name
            with urlopen(SOURCE + remote, timeout=120) as response, staged.open("wb") as output:
                shutil.copyfileobj(response, output)
            verify(staged, digest)
            staged.replace(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--yes", action="store_true", help="Download about 261 MB from Hugging Face")
    if not parser.parse_args().yes:
        parser.exit(message="Re-run with --yes to install the local Hindi model (261 MB).\n")
    install()
    print(f"Verified Hindi files in {DIRECTORY}")
