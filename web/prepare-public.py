"""Add static hosting metadata and notices for distributed dependencies."""
from pathlib import Path

root = Path(__file__).resolve().parent
output = root / "dist-pages"
(output / ".nojekyll").touch()
packages = ["@fontsource-variable/fraunces", "@fontsource-variable/source-sans-3",
            "react", "react-dom", "scheduler"]
credits = [(root.parent / "LICENSE").read_text(encoding="utf8")]
credits.append("Cooking with Laura Homemade Pasta — Northampton Community Television\n"
               "https://commons.wikimedia.org/wiki/File:Cooking_with_Laura_Homemade_Pasta.webm\n"
               "CC BY 3.0 https://creativecommons.org/licenses/by/3.0/\n"
               "First 75 seconds, transcoded to MP4 and captioned.")
credits.extend(name + "\n" + (root / "node_modules" / name / "LICENSE").read_text(encoding="utf8")
               for name in packages)
(output / "licenses.txt").write_text("\n\n".join(credits), encoding="utf8")
