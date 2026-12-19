"""Stage the SAM code package from an explicit allowlist and verify it.

    python integrations/sam/prepare.py [--out DIR]

The default output is integrations/sam/build/package, which template.yaml uses
as CodeUri and which is ignored by integrations/sam/.gitignore. The output
directory is replaced only when it holds a previous staging manifest, so the
script never deletes an unrelated folder. Nothing is downloaded or installed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
DEFAULT_OUT = HERE / "build" / "package"
MANIFEST = "virasat-sam-manifest.json"

# (source, destination inside the package). Only public source files.
ALLOWLIST = (
    (REPO / "core.py", "core.py"),
    (HERE / "src" / "app.py", "app.py"),
    (HERE / "src" / "virasat_sam" / "__init__.py", "virasat_sam/__init__.py"),
    (HERE / "src" / "virasat_sam" / "adapter.py", "virasat_sam/adapter.py"),
    (HERE / "src" / "virasat_sam" / "operations.py", "virasat_sam/operations.py"),
    (HERE / "src" / "virasat_sam" / "planner.py", "virasat_sam/planner.py"),
)
FORBIDDEN_PARTS = {"private", ".git", ".venv", "models", ".aws", "node_modules", "web", "media", "agents"}
FORBIDDEN_SUFFIXES = {".mp4", ".webm", ".mov", ".wav", ".jpg", ".jpeg", ".png", ".pem", ".env", ".gguf",
                      ".safetensors", ".bin", ".onnx", ".log", ".key"}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _safe_out(out: Path) -> Path:
    out = out.resolve()
    if out == REPO or REPO.is_relative_to(out) or out in (HERE, HERE / "src"):
        raise SystemExit("Refusing to stage into the repository root or source folder")
    if out.exists():
        if not out.is_dir() or (any(out.iterdir()) and not (out / MANIFEST).is_file()):
            raise SystemExit(f"Refusing to replace {out}: it is not a previous staging folder")
    return out


def stage(out: Path = DEFAULT_OUT) -> dict:
    out = _safe_out(Path(out))
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    files = {}
    for source, dest in ALLOWLIST:
        target = out / dest
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        files[dest] = sha256(target)
    manifest = {"files": files, "note": "Local SAM emulation package. Not for deployment."}
    (out / MANIFEST).write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    verify(out)
    return manifest


def verify(out: Path = DEFAULT_OUT) -> list[str]:
    """Fail unless the package holds exactly the allowlisted files with matching hashes."""
    out = Path(out).resolve()
    manifest = json.loads((out / MANIFEST).read_text(encoding="utf-8"))
    expected = {dest for _, dest in ALLOWLIST}
    found = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
    found = [f for f in found if f != MANIFEST]
    problems = []
    if set(found) != expected:
        problems.append(f"unexpected file set: extra={sorted(set(found) - expected)} "
                        f"missing={sorted(expected - set(found))}")
    for rel in found:
        parts = set(Path(rel).parts[:-1])
        if parts & FORBIDDEN_PARTS or Path(rel).suffix.lower() in FORBIDDEN_SUFFIXES:
            problems.append(f"forbidden path {rel}")
    sources = {dest: source for source, dest in ALLOWLIST}
    for rel in expected & set(found):
        digest = sha256(out / rel)
        if digest != manifest["files"].get(rel) or digest != sha256(sources[rel]):
            problems.append(f"hash mismatch {rel}")
    if problems:
        raise SystemExit("Package verification failed: " + "; ".join(problems))
    return found


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args(argv)
    files = verify(args.out) if args.verify_only else sorted(stage(args.out)["files"])
    print(f"Verified {len(files)} allowlisted files in {Path(args.out).resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
