"""Validate the integration version, release tags, and squash PR titles."""

import argparse
import json
import re
from pathlib import Path

MANIFEST = Path(__file__).resolve().parents[1] / "custom_components/qcells/manifest.json"
VERSION = re.compile(r"[1-9][0-9]{3}\.(?:0[1-9]|1[0-2])\.(?:0|[1-9][0-9]*)")
TITLE = re.compile(
    r"(?:build|chore|ci|docs|feat|fix|perf|refactor|revert|style|test|tests)"
    r"(?:\([^\s()]+\))?!?: \S[^\r\n]*"
)


def manifest_version(path=MANIFEST):
    with path.open(encoding="utf-8") as manifest:
        version = json.load(manifest)["version"]
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise ValueError("Manifest version must use CalVer (YYYY.MM.PATCH), e.g. 2026.12.0.")
    return version


def check_tag(tag, version):
    if tag != f"v{version}":
        raise ValueError(f"Release tag must be v{version}, matching the manifest.")


def check_title(title):
    if not TITLE.fullmatch(title):
        raise ValueError("PR title must use Conventional Commits, e.g. feat(mqtt): Add sensor.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="check", required=True)
    subparsers.add_parser("manifest")
    subparsers.add_parser("tag").add_argument("tag")
    subparsers.add_parser("title").add_argument("title")
    args = parser.parse_args()
    try:
        if args.check == "title":
            check_title(args.title)
        else:
            version = manifest_version()
            if args.check == "tag":
                check_tag(args.tag, version)
    except (ValueError, KeyError, OSError) as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()
