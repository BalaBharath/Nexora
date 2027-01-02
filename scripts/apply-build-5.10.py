from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = "4b4d41ac074f7bb2de8b805e6c545c85eefc12e0"
RELEASE = "Nexora Build 5.10.0 Mode-Aware Paper Risk Governance"

PAPER_PATH = Path("apps/api/app/services/unified_paper.py")
API_PATH = Path("apps/api/app/api/paper_engine.py")
MAIN_PATH = Path("apps/api/app/main.py")
README_PATH = Path("README.md")
MANIFEST_PATH = Path("BUILD_MANIFEST.json")
SERVICE_PATH = Path("apps/api/app/services/paper_mode_risk.py")
TEST_PATH = Path("tests/test_paper_mode_risk.py")
DOC_PATH = Path("docs/BUILDS_5.10_MODE_AWARE_RISK.md")
HANDOFF_PATH = Path("README-BUILD-5.10.txt")
SCRIPT_PATH = Path("scripts/apply-build-5.10.py")

OLD_LIVE_ENTRY_CHECK = '''                    if purpose == "ENTRY":
                        active = conn.execute(
                            """SELECT COUNT(*) AS n FROM paper_engine_positions
                               WHERE mode=? AND portfolio_key=? AND symbol=? AND status!='CLOSED'""",
                            (mode, portfolio_key, symbol),
                        ).fetchone()["n"]
                        pending = conn.execute(
                            """SELECT COUNT(*) AS n FROM paper_engine_orders
                               WHERE mode=? AND portfolio_key=? AND symbol=? AND purpose='ENTRY'
                               AND status IN ('SUBMITTED','ACCEPTED','PARTIALLY_FILLED')""",
                            (mode, portfolio_key, symbol),
                        ).fetchone()["n"]
                        if int(active or 0) + int(pending or 0):
                            raise ValueError("An open or pending paper entry already exists for this symbol and portfolio.")
                        from .portfolio_risk import evaluate_paper_entry
                        risk = evaluate_paper_entry(symbol=symbol, side=side, quantity_units=quantity, conn=conn)
                        if not risk["approved"]:
                            raise ValueError("Portfolio risk governor rejected entry: " + "; ".join(risk["reasons"]))
'''

HISTORICAL_EXIT_ANCHOR = '''        elif purpose == "EXIT":
            position = conn.execute(
                "SELECT * FROM paper_engine_positions WHERE position_id=? AND mode=? AND portfolio_key=?",
                (position_id, mode, portfolio_key),
            ).fetchone()
'''

API_IMPORT_ANCHOR = '''    get_paper_engine_reconciliation_run,
)
router = APIRouter'''

API_RISK_IMPORT = '''    get_paper_engine_reconciliation_run,
)
from ..services.paper_mode_risk import paper_mode_risk_snapshot
router = APIRouter'''

API_ROUTE = '''

@router.get("/risk")
def paper_mode_risk(mode: Literal["LIVE_PAPER", "HISTORICAL_PAPER"] = "LIVE_PAPER",
                    portfolio_key: str = "default"):
    try:
        return paper_mode_risk_snapshot(mode=mode, portfolio_key=portfolio_key)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
'''

README_OLD = "**Release:** Build 5.9.0 — Paper Engine Recovery and Reconciliation"
README_MARKER = "## Nexora Build 5.9.0\n\nPaper-engine recovery diagnostics: a full-ledger consistency scan, separate pending-order/open-position status, and append-only reconciliation reports. The original trade ledger is never automatically repaired or rewritten."
README_NEW = "## Nexora Build 5.10.0\n\nMode-aware paper risk governance: Live-Paper keeps its account-wide concentration and realized-risk gates; Historical-Paper gains equivalent position-slot checks isolated to each portfolio book. The two modes remain separate and real broker execution remains disabled."

TARGETS = (
    PAPER_PATH, API_PATH, MAIN_PATH, README_PATH, MANIFEST_PATH,
)
RELEASE_FILES = (
    PAPER_PATH, API_PATH, MAIN_PATH, README_PATH, SERVICE_PATH, TEST_PATH,
    DOC_PATH, HANDOFF_PATH, SCRIPT_PATH,
)


def fail(message: str) -> None:
    raise SystemExit(f"Build 5.10 apply stopped: {message}")


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        fail(f"expected one exact anchor for {label}; found {count}")
    return source.replace(old, new, 1)


def run_git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=ROOT, text=True, encoding="utf-8",
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    if result.returncode:
        fail(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout.strip()


def git_blob_hash(path: Path) -> str:
    return run_git("hash-object", "--", path.as_posix())


def main() -> None:
    if not ROOT.is_dir():
        fail("project root was not found")
    branch = run_git("branch", "--show-current")
    if branch != "main":
        fail(f"expected branch main, found {branch!r}; switch to main and pull first")
    head = run_git("rev-parse", "HEAD")
    if head != BASELINE:
        fail(f"expected baseline {BASELINE}, found {head}; update local main before applying")

    for path in (*RELEASE_FILES,):
        if not (ROOT / path).is_file():
            fail(f"required overlay/project file is missing: {path.as_posix()}")

    dirty = run_git("status", "--porcelain", "--", *(p.as_posix() for p in TARGETS))
    if dirty:
        fail("one or more target files already have local changes; review/stash them before applying:\n" + dirty)

    paper = (ROOT / PAPER_PATH).read_text(encoding="utf-8")
    api = (ROOT / API_PATH).read_text(encoding="utf-8")
    main_source = (ROOT / MAIN_PATH).read_text(encoding="utf-8")
    readme = (ROOT / README_PATH).read_text(encoding="utf-8")
    manifest = json.loads((ROOT / MANIFEST_PATH).read_text(encoding="utf-8"))

    # Validate all packaged Python files before changing any project source.
    for source_path in (SERVICE_PATH, TEST_PATH, SCRIPT_PATH):
        try:
            ast.parse((ROOT / source_path).read_text(encoding="utf-8"), filename=source_path.as_posix())
        except SyntaxError as exc:
            fail(f"packaged Python syntax failed in {source_path}: {exc}")

    paper = replace_once(paper, 'PAPER_ENGINE_VERSION = "5.8.0"',
                         'PAPER_ENGINE_VERSION = "5.10.0"', "paper engine version alignment")
    paper = replace_once(paper, OLD_LIVE_ENTRY_CHECK,
                         '''                    if purpose == "ENTRY":
                        from .paper_mode_risk import evaluate_paper_entry_risk
                        risk = evaluate_paper_entry_risk(
                            mode=mode, symbol=symbol, side=side, quantity_units=quantity,
                            portfolio_key=portfolio_key, conn=conn,
                        )
                        if not risk["approved"]:
                            raise ValueError("Mode-aware portfolio risk governor rejected entry: " + "; ".join(risk["reasons"]))
''', "Live-Paper shared risk decision")
    paper = replace_once(paper, HISTORICAL_EXIT_ANCHOR,
                         '''        elif purpose == "ENTRY":
            from .paper_mode_risk import evaluate_paper_entry_risk
            risk = evaluate_paper_entry_risk(
                mode=mode, symbol=symbol, side=side, quantity_units=quantity,
                portfolio_key=portfolio_key, conn=conn,
            )
            if not risk["approved"]:
                status, rejection = "REJECTED", "; ".join(risk["reasons"])
        elif purpose == "EXIT":
            position = conn.execute(
                "SELECT * FROM paper_engine_positions WHERE position_id=? AND mode=? AND portfolio_key=?",
                (position_id, mode, portfolio_key),
            ).fetchone()
''', "Historical-Paper entry risk decision")
    paper = replace_once(
        paper,
        '"risk_review": "LIVE_PORTFOLIO_GOVERNOR" if mode == "LIVE_PAPER" else "HISTORICAL_RESEARCH_SIMULATION",',
        '"risk_review": "LIVE_PORTFOLIO_GOVERNOR" if mode == "LIVE_PAPER" else "HISTORICAL_BOOK_GOVERNOR",',
        "mode-specific order risk review label",
    )

    api = replace_once(api, API_IMPORT_ANCHOR, API_RISK_IMPORT, "mode-risk API import")
    api = api.rstrip() + API_ROUTE + "\n"
    main_source = replace_once(main_source, 'version="5.9.0"', 'version="5.10.0"', "FastAPI version")
    main_source = replace_once(main_source, '"release": "5.9.0"', '"release": "5.10.0"', "root release")
    readme = replace_once(readme, README_OLD,
                          "**Release:** Build 5.10.0 — Mode-Aware Paper Risk Governance",
                          "README release line")
    readme = replace_once(readme, README_MARKER, README_MARKER + "\n\n" + README_NEW,
                          "README Build 5.10 insertion point")

    # All replacements are complete. Only now write the project source files.
    (ROOT / PAPER_PATH).write_text(paper, encoding="utf-8", newline="\n")
    (ROOT / API_PATH).write_text(api, encoding="utf-8", newline="\n")
    (ROOT / MAIN_PATH).write_text(main_source, encoding="utf-8", newline="\n")
    (ROOT / README_PATH).write_text(readme, encoding="utf-8", newline="\n")

    manifest["release"] = RELEASE
    manifest["baseline_branch"] = "main"
    manifest["baseline_commit"] = BASELINE
    files = manifest.setdefault("files", {})
    for path in RELEASE_FILES:
        if not (ROOT / path).is_file():
            fail(f"cannot hash missing file: {path.as_posix()}")
        files[path.as_posix()] = git_blob_hash(path)

    manifest["validation"] = {
        "overlay_python_syntax": "Passed before source writes",
        "focused_mode_risk_tests": "Must pass locally before approval",
        "live_and_historical_risk_regressions": "Must pass locally before approval",
        "full_project_suite": "Must pass scripts/run-tests.ps1 before approval",
        "dashboard_production_build": "Must pass locally before approval",
    }
    manifest["safety"] = {
        "provider_network_requests_during_apply": 0,
        "historical_downloads": 0,
        "archive_writes_during_apply": 0,
        "paper_orders_created_during_apply": 0,
        "broker_orders_sent": 0,
        "live_trading_enabled": False,
    }
    manifest["excluded"] = [
        ".data/", ".env", ".venv/", "node_modules/", "SQLite databases",
        "AWS/FRED/broker credentials", "downloaded market data",
    ]
    (ROOT / MANIFEST_PATH).write_text(json.dumps(manifest, indent=2) + "\n",
                                      encoding="utf-8", newline="\n")

    mismatches = []
    for rel, expected in files.items():
        path = Path(rel)
        if not (ROOT / path).is_file():
            mismatches.append(f"missing:{rel}")
            continue
        actual = git_blob_hash(path)
        if actual != expected:
            mismatches.append(f"hash:{rel}:{expected}:{actual}")
    if mismatches:
        fail("manifest hash verification failed:\n" + "\n".join(mismatches))

    print("Applied Nexora Build 5.10.0 Mode-Aware Paper Risk Governance.")
    print("Live-Paper retains its account-wide governor and realized-risk circuit breaker.")
    print("Historical-Paper now enforces isolated five-slot / one-per-pair portfolio limits.")
    print("Added read-only mode-specific risk snapshot endpoint.")
    print(f"Verified {len(files)} manifest file hashes using Git blob hashing.")
    print("No market data was downloaded, no archives were modified, and no orders were created.")
    print("Next: run focused tests and scripts\\run-tests.ps1; do not commit/push before owner approval.")


if __name__ == "__main__":
    main()
