"""Add static hosting metadata and notices for distributed dependencies."""
from pathlib import Path

root = Path(__file__).resolve().parent
output = root / "dist-pages"
(output / ".nojekyll").touch()
packages = ["@fontsource-variable/fraunces", "@fontsource-variable/source-sans-3",
            "react", "react-dom", "scheduler"]
credits = [(root.parent / "LICENSE").read_text(encoding="utf8")]
credits.extend(name + "\n" + (root / "node_modules" / name / "LICENSE").read_text(encoding="utf8")
               for name in packages)
(output / "licenses.txt").write_text("\n\n".join(credits), encoding="utf8")
