"""
make_release_zip.py - for the project's maintainer, not for users.

Zips the Greek word database for a GitHub Release and records its checksum
in first_run/database.json, which the Setup window uses to check downloads.

    py first_run/make_release_zip.py [path\\to\\nt.sqlite]

Then:
  1. Commit first_run/database.json.
  2. On GitHub: Releases > Draft a new release, and attach
     greek_analysis_tool/dist/nt.sqlite.zip (keep that exact file name).
If you publish a new database later, run this again and commit the new
database.json at the same time, or downloads will fail the checksum check.
"""

import hashlib
import json
import os
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from first_run import checks  # noqa: E402

URL = "https://github.com/BrutalApe/bible_study_tools/releases/latest/download/nt.sqlite.zip"
OUT = os.path.join(checks.GREEK, "dist", "nt.sqlite.zip")


def main():
    source = sys.argv[1] if len(sys.argv) > 1 else checks.DB_PATH
    ok, message = checks.database_ok(source)
    if not ok:
        sys.exit(f"{source}: {message}")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.write(source, "nt.sqlite")
    digest = hashlib.sha256()
    with open(OUT, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    info = {"url": URL, "sha256": digest.hexdigest(), "size": os.path.getsize(OUT)}
    with open(checks.DOWNLOAD_INFO, "w", encoding="utf-8") as f:
        json.dump(info, f, indent=2)
        f.write("\n")
    print(f"Database: {message}")
    print(f"Wrote {OUT} ({info['size'] / 1e6:.1f} MB)")
    print(f"SHA-256 {info['sha256']}")
    print(f"Saved to {checks.DOWNLOAD_INFO}")


if __name__ == "__main__":
    main()
