"""Turn a saved depsweep --json report into an offline review checklist."""

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path


def versions(current: str, wanted: str) -> str:
    if not wanted:
        return f"current {current}" if current else "no version reported"
    if not current:
        return f"wanted {wanted}"
    if current == wanted:
        return f"{current} (unchanged)"
    return f"{current} -> {wanted}"


def entries(data: dict, key: str) -> list:
    if not isinstance(data[key], list):
        raise ValueError(f"expected a list for {key}")
    return data[key]


def checklist(report: dict) -> str:
    sections = []
    excluded = []
    for repo in entries(report, "repos"):
        status = repo["state"]["status"]
        if status in ("skipped", "error", "reverted"):
            reason = repo["state"]["reason"] or "no reason reported"
            excluded.append(f"- {repo['repo']} ({status}): {reason}")
            continue

        groups = defaultdict(list)
        for item in entries(repo, "held"):
            groups[item["reason"]].append(
                f"{item['name']}: {versions(item['current'], item['wanted'])}"
            )
        # A failed batch can list every attempted upgrade under reverted.
        if status == "branch-left":
            for item in entries(repo, "reverted"):
                groups["Reverted by bisection"].append(
                    f"{item['name']}: {versions(item['from'], item['to'])}"
                )
        if groups:
            lines = [f"## {repo['repo']} ({repo['manager']}, {status})"]
            for reason, packages in groups.items():
                lines.append(f"### {reason}")
                lines.extend(f"- [ ] {package}" for package in packages)
            sections.append("\n".join(lines))

    if not sections:
        sections.append("No held dependencies to review.")
    if excluded:
        heading = "## Skipped or failed repos (excluded from checklist)"
        sections.append("\n".join([heading, *excluded]))
    return "\n\n".join(sections)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", help="saved JSON file or - for standard input")
    args = parser.parse_args()
    try:
        if args.report == "-":
            report = json.load(sys.stdin)
        else:
            with Path(args.report).open(encoding="utf-8") as source:
                report = json.load(source)
        output = checklist(report)
    except OSError as exc:
        parser.error(str(exc))
    except (ValueError, KeyError, TypeError) as exc:
        parser.error(f"invalid depsweep report: {exc}")
    print(output)


if __name__ == "__main__":
    main()
