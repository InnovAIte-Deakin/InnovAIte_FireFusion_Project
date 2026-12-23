
import ast
import re
import textwrap
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

# -----------------------------
# Load workflow
# -----------------------------

workflow = (
    Path(__file__).resolve().parents[1]
    / "workflows"
    / "pr-labeler.yml"
)

# Extract embedded Python without executing GitHub API calls.
source = workflow.read_text(encoding="utf-8")
code = source.split("python3 <<'PY'\n", 1)[1]
code = code.rsplit("\n          PY", 1)[0]
code = textwrap.dedent(code)

tree = ast.parse(code)

print("PASS: Python syntax")

# -----------------------------
# Extract classification logic
# -----------------------------

names = {
    "TRIMESTERS",
    "SCHEDULE_EXPIRY",
    "STREAM_COLOURS",
    "trimester_label",
    "stream_labels",
}

selected = []

for node in tree.body:
    if isinstance(node, ast.FunctionDef) and node.name in names:
        selected.append(node)

    elif isinstance(node, ast.Assign):
        if any(
            isinstance(t, ast.Name) and t.id in names
            for t in node.targets
        ):
            selected.append(node)

namespace = {
    "datetime": datetime,
    "ZoneInfo": ZoneInfo,
    "re": re,
}

exec(
    compile(
        ast.Module(body=selected, type_ignores=[]),
        "<test>",
        "exec",
    ),
    namespace,
)

trimester = namespace["trimester_label"]
streams = namespace["stream_labels"]

# -----------------------------
# Classification tests
# -----------------------------

tests = {
    # Trimester classification

    "Historical PR skipped":
        trimester("2026-05-01T00:00:00Z") is None,

    "T3 2026":
        trimester("2026-12-21T00:00:00Z") == "T3 2026",

    "T1 2027":
        trimester("2027-03-01T00:00:00Z") == "T1 2027",

    "T2 2027":
        trimester("2027-07-01T00:00:00Z") == "T2 2027",

    "T3 2027":
        trimester("2027-11-01T00:00:00Z") == "T3 2027",

    "Expired schedule":
        trimester("2028-03-01T00:00:00Z") is None,

    # Original stream classification

    "BF":
        streams("", [
            "ai-modelling/src/models/bushfire/convlstm.py",
        ]) == {"BF"},

    "DE":
        streams("", [
            "data-engineering/pipelines/test.py",
        ]) == {"DE"},

    "FE":
        streams("", [
            "frontend/client/src/App.jsx",
        ]) == {"FE"},

    "BE":
        streams("", [
            "backend/model-api/app/main.py",
        ]) == {"BE"},

    "MI":
        streams("", [
            "ai-modelling/src/models/misinformation/deberta.py",
        ]) == {"MI"},

    "GitHub":
        streams("", [
            ".github/workflows/pr-labeler.yml",
        ]) == {"GitHub"},

    "Multiple streams":
        streams("", [
            "frontend/App.jsx",
            "backend/main.py",
        ]) == {"FE", "BE"},

    "Title tag":
        streams("[BF] Update training", [
            "ai-modelling/requirements.txt",
        ]) == {"BF"},

    "Unknown component":
        streams("", [
            "unknown/file.txt",
        ]) == set(),

    # Stefan's regression tests

    "PR #305 - Burning cell analysis":
        streams("", [
            ".gitignore",
            "ai-modelling/docs/burning_cell_analysis.md",
            "ai-modelling/notebooks/exploratory/burning_cell_analysis.py",
        ]) == {"BF"},

    "PR #306 - Burning cell recommendations":
        streams("", [
            "ai-modelling/docs/burning_cell_recommendation.md",
            "ai-modelling/notebooks/exploratory/summarise_historic_fires.py",
        ]) == {"BF"},

    # Alina's regression tests

    "Shared AI metrics":
        streams("", [
            "ai-modelling/src/evaluation/metrics.py",
        ]) == {"BF", "MI"},

    "Shared AI requirements":
        streams("", [
            "ai-modelling/requirements.txt",
        ]) == {"BF", "MI"},

    "Shared AI API":
        streams("", [
            "ai-modelling/api/main.py",
        ]) == {"BF", "MI"},

    "BF training plan":
        streams("", [
            "ai-modelling/docs/t3_tuning_training_plan.md",
        ]) == {"BF"},

    "MI title override":
        streams("[MI] Update dependencies", [
            "ai-modelling/requirements.txt",
        ]) == {"MI"},

    "Infrastructure directory":
        streams("", [
            "infrastructure/kubernetes/deployment.yml",
        ]) == {"Infrastructure"},

    "Root Makefile":
        streams("", [
            "Makefile",
        ]) == {"GitHub"},

    "Root gitignore":
        streams("", [
            ".gitignore",
        ]) == {"GitHub"},

    "SonarQube configuration":
        streams("", [
            "sonar-project.properties",
        ]) == {"GitHub"},

    "Root configuration with backend":
        streams("", [
            ".gitignore",
            "backend/main.py",
        ]) == {"BE"},

    "BF with shared requirements":
        streams("", [
            "ai-modelling/src/models/bushfire/convlstm.py",
            "ai-modelling/requirements.txt",
        ]) == {"BF"},

    # Additional infrastructure tests

    "Infrastructure title tag":
        streams("[Infrastructure] Deployment update", [
            "unknown/file.txt",
        ]) == {"Infrastructure"},

    "Infrastructure and GitHub":
        streams("", [
            "infrastructure/terraform/main.tf",
            ".github/workflows/terraform.yml",
        ]) == {"Infrastructure", "GitHub"},

    "Infrastructure and backend":
        streams("", [
            "infrastructure/kubernetes/deployment.yml",
            "backend/main.py",
        ]) == {"Infrastructure", "BE"},
}

# -----------------------------
# Report results
# -----------------------------

print("\nRunning PR classification tests...\n")

for name, passed in tests.items():
    status = "PASS" if passed else "FAIL"
    print(f"{status}: {name}")

passed = sum(tests.values())
failed = len(tests) - passed

print("\n--------------------------------")
print(f"Total tests: {len(tests)}")
print(f"Passed: {passed}")
print(f"Failed: {failed}")
print(f"Result: {passed}/{len(tests)} tests passed")
print("--------------------------------")

if failed:
    raise SystemExit(1)

print("All classification tests passed.")
