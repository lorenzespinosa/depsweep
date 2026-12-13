"""Run the offline checklist against synthetic reports from the real renderer."""

import json
import subprocess
import sys
from pathlib import Path

from depsweep.models import Held, Major, RepoResult, Upgrade, VerifyResult
from depsweep.report import render_json, to_json_payload

SCRIPT = Path(__file__).parents[1] / "examples" / "review_holds.py"


def review(*results):
    payload = to_json_payload(Path("."), "sample", False, list(results))
    return subprocess.run(
        [sys.executable, str(SCRIPT), "-"], input=render_json(payload),
        text=True, capture_output=True,
    )


def test_groups_holds_by_repo_and_reason_without_upgrades_or_majors():
    result = review(
        RepoResult(
            "app", "branch-left", manager="pnpm",
            held=(
                Held("a", "1.0", "1.2", "exact pin"),
                Held("b", "1.1", "1.3", "range not auto-upgraded"),
                Held("c", "2.0", "2.1", "exact pin"),
            ),
            upgrades=(Upgrade("landed", "1.0", "1.1"),),
            majors=(Major("next", "1.0", "2.0"),),
        ),
        RepoResult("lib", "clean", held=(Held("a", "1.1", "1.2", "exact pin"),)),
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        "## app (pnpm, branch-left)",
        "### exact pin",
        "- [ ] a: 1.0 -> 1.2",
        "- [ ] c: 2.0 -> 2.1",
        "### range not auto-upgraded",
        "- [ ] b: 1.1 -> 1.3",
        "",
        "## lib (npm, clean)",
        "### exact pin",
        "- [ ] a: 1.1 -> 1.2",
    ]


def test_only_a_partial_rollback_identifies_a_culprit():
    result = review(
        RepoResult("web", "branch-left", reverted=(Upgrade("kit", "1", "2"),)),
        RepoResult("busy", "skipped", reason="dirty worktree"),
        RepoResult("tools", "error", reason="invalid JSON"),
        RepoResult(
            "db", "reverted", reason="whole batch reverted",
            held=(Held("pin", "1", "2", "exact pin"),),
            reverted=(Upgrade("unknown", "1", "2"),),
        ),
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        "## web (npm, branch-left)",
        "### Reverted by bisection",
        "- [ ] kit: 1 -> 2",
        "",
        "## Skipped or failed repos (excluded from checklist)",
        "- busy (skipped): dirty worktree",
        "- tools (error): invalid JSON",
        "- db (reverted): whole batch reverted",
    ]


def test_no_holds_is_not_an_all_clear_for_excluded_repos():
    for results in [(), (RepoResult("ok", "clean"),), (RepoResult("bad", "error"),)]:
        result = review(*results)
        assert result.returncode == 0, result.stderr
        assert result.stdout.startswith("No held dependencies to review.\n")
        assert "[ ]" not in result.stdout
        if results and results[0].failed:
            assert "bad (error): no reason reported" in result.stdout


def test_pip_holds_do_not_imply_an_upgrade_when_none_was_reported():
    result = review(RepoResult(
        "tools", "dry-run", manager="pip",
        held=(
            Held("kit", "1.0", "1.0", "exact pin"),
            Held("source", "", "", "direct URL"),
            Held("fresh", "", "1.5", "exact pin"),
        ),
    ))
    assert result.returncode == 0, result.stderr
    assert "tools (pip, dry-run)" in result.stdout
    assert "kit: 1.0 (unchanged)" in result.stdout
    assert "source: no version reported" in result.stdout
    assert "fresh: wanted 1.5" in result.stdout
    assert "->" not in result.stdout


def test_example_report_matches_renderer():
    results = [
        RepoResult(
            "storefront", "branch-left", branch="dep-sweep-demo",
            reason="reverted: cart-rules broke tests",
            upgrades=(Upgrade("price-format", "1.2.0", "1.2.1"),),
            reverted=(Upgrade("cart-rules", "2.3.0", "2.4.0"),),
            held=(Held("receipt-kit", "1.5.0", "1.5.0", "exact pin"),),
            verify=VerifyResult("test", True),
        ),
        RepoResult("warehouse", "skipped", reason="dirty worktree"),
    ]
    sample = SCRIPT.with_name("held-report.json")
    assert sample.is_file()
    assert json.loads(sample.read_text(encoding="utf-8")) == to_json_payload(
        Path("."), "dep-sweep-demo", False, results,
    )


def test_example_checklist_from_checkout():
    result = subprocess.run(
        [sys.executable, "examples/review_holds.py", "examples/held-report.json"],
        cwd=SCRIPT.parents[1], stdin=subprocess.DEVNULL, text=True, capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        "## storefront (npm, branch-left)",
        "### exact pin",
        "- [ ] receipt-kit: 1.5.0 (unchanged)",
        "### Reverted by bisection",
        "- [ ] cart-rules: 2.3.0 -> 2.4.0",
        "",
        "## Skipped or failed repos (excluded from checklist)",
        "- warehouse (skipped): dirty worktree",
    ]


def test_reads_a_saved_report_without_changing_it(tmp_path):
    report = tmp_path / "report.json"
    repo = RepoResult("app", "applied", manager="pip",
                      held=(Held("tool", "1.0", "", "direct URL"),))
    text = render_json(to_json_payload(tmp_path, "sample", False, [repo]))
    report.write_text(text, encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(report)], stdin=subprocess.DEVNULL,
        text=True, capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    assert "- [ ] tool: current 1.0" in result.stdout
    assert report.read_text(encoding="utf-8") == text


def test_bad_input_never_looks_like_an_empty_checklist():
    for text in ["not JSON", "{}", '{"repos": {}}', '{"repos": [{}]}']:
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "-"], input=text, text=True, capture_output=True,
        )
        assert result.returncode == 2
        assert result.stdout == ""
        assert "invalid depsweep report" in result.stderr
        assert "Traceback" not in result.stderr
