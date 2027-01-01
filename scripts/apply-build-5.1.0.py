from pathlib import Path
import os
import re

ROOT = Path(__file__).resolve().parents[1]


def require_file(relative: str) -> Path:
    path = ROOT / relative
    if not path.is_file():
        raise FileNotFoundError(f"Required build file is missing: {relative}")
    return path


def read_text(relative: str) -> tuple[str, str]:
    path = require_file(relative)
    raw = path.read_bytes().decode("utf-8")
    newline = "\r\n" if "\r\n" in raw else "\n"
    return raw.replace("\r\n", "\n"), newline


def patch_exact(content: str, relative: str, old: str, new: str) -> str:
    if new in content:
        return content
    count = content.count(old)
    if count != 1:
        raise RuntimeError(
            f"{relative}: expected one exact integration point, found {count}. "
            "No project files have been changed."
        )
    return content.replace(old, new, 1)


def integrate_page_type(content: str) -> str:
    if "'Research Protocol'" in content.splitlines()[0:20].__str__():
        # Other occurrences (e.g. navigation) are handled separately below.
        pass
    match = re.search(r"(?m)^type Page = (.+)$", content)
    if not match:
        raise RuntimeError("App.tsx: could not locate the Page type declaration.")
    declaration = match.group(0)
    if "'Research Protocol'" in declaration:
        return content
    if " | 'Data Hub'" not in declaration:
        raise RuntimeError(
            "App.tsx: Page type has an unexpected shape; no files were changed."
        )
    updated = declaration.replace(
        " | 'Data Hub'", " | 'Research Protocol' | 'Data Hub'", 1
    )
    return content.replace(declaration, updated, 1)


def integrate_navigation(content: str) -> str:
    entry = (
        "  { page: 'Research Protocol', description: 'Provider setup and five-year validation controls', group: 'Research' },\n"
    )
    if entry.strip() in content:
        return content
    anchor = "  { page: 'Research Lab', description: 'Hypotheses and model registry', group: 'Research' },\n"
    return patch_exact(content, "apps/dashboard/src/App.tsx", anchor, anchor + entry)


def integrate_research_page(content: str) -> str:
    if "if (page === 'Research Protocol')" in content:
        return content
    match = re.search(r"(?m)^(    if \(page === 'Data Hub'\) return .+)$", content)
    if not match:
        raise RuntimeError(
            "App.tsx: could not locate the Data Hub render branch; no project files were changed."
        )
    branch = (
        '    if (page === \'Research Protocol\') return <><PageHeading '
        'eyebrow="FIVE-YEAR VALIDATION CONTROL" title="Research protocol" '
        'subtitle="Verify provider setup, define the 2-year development / '
        'year-3-onward locked out-of-sample split, and inspect live multi-timeframe confluence." '
        '/><ResearchProtocolPanel /></>\n'
    )
    return content[:match.start()] + branch + content[match.start():]


def main() -> None:
    required = [
        "apps/api/app/services/research_protocol.py",
        "apps/api/app/api/research_protocol.py",
        "apps/dashboard/src/ResearchProtocolPanel.tsx",
        "tests/test_research_protocol.py",
        "docs/BUILD_4.9_TO_5.1_RESEARCH_FOUNDATION.md",
        "apps/api/app/main.py",
        "apps/dashboard/src/App.tsx",
        "README.md",
    ]
    for item in required:
        require_file(item)

    # Read and validate all target files in memory before changing any project file.
    main_text, main_newline = read_text("apps/api/app/main.py")
    app_text, app_newline = read_text("apps/dashboard/src/App.tsx")
    readme_text, readme_newline = read_text("README.md")

    main_text = patch_exact(
        main_text,
        "apps/api/app/main.py",
        "from .api.automation_platform import router as automation_platform_router\n",
        "from .api.automation_platform import router as automation_platform_router\n"
        "from .api.research_protocol import router as research_protocol_router\n",
    )
    main_text = patch_exact(
        main_text,
        "apps/api/app/main.py",
        "app.include_router(automation_platform_router)\n",
        "app.include_router(automation_platform_router)\n"
        "app.include_router(research_protocol_router)\n",
    )
    if 'version="5.1.0"' not in main_text:
        main_text = patch_exact(
            main_text, "apps/api/app/main.py", 'version="4.5.0"', 'version="5.1.0"'
        )
    if '"release": "5.1.0"' not in main_text:
        main_text = patch_exact(
            main_text, "apps/api/app/main.py", '"release": "4.5.0"', '"release": "5.1.0"'
        )

    app_text = patch_exact(
        app_text,
        "apps/dashboard/src/App.tsx",
        "import AutomationCenterPanel from './AutomationCenterPanel'\n",
        "import AutomationCenterPanel from './AutomationCenterPanel'\n"
        "import ResearchProtocolPanel from './ResearchProtocolPanel'\n",
    )
    app_text = integrate_page_type(app_text)
    app_text = integrate_navigation(app_text)
    app_text = integrate_research_page(app_text)

    marker = "## Builds 4.9.0–5.1.0 — Research foundation"
    if marker not in readme_text:
        readme_text += (
            "\n\n" + marker + "\n\n"
            "Adds a local provider-readiness inventory, strict quote/source provenance contract, "
            "five-year chronological development/out-of-sample planner (2 years + year 3 onward), "
            "and read-only multi-timeframe opportunity confluence. No data is downloaded and no "
            "orders are created. See `docs/BUILD_4.9_TO_5.1_RESEARCH_FOUNDATION.md`.\n"
        )

    staged = {
        "apps/api/app/main.py": (main_text, main_newline),
        "apps/dashboard/src/App.tsx": (app_text, app_newline),
        "README.md": (readme_text, readme_newline),
    }

    # Write staged files atomically, preserving the existing line-ending convention.
    for relative, (content, newline) in staged.items():
        target = ROOT / relative
        temp = target.with_name(target.name + ".nexora-tmp")
        temp.write_bytes(content.replace("\n", newline).encode("utf-8"))
        os.replace(temp, target)

    print("Applied Nexora Builds 4.9.0–5.1.0 integration successfully.")
    print("- Registered the research-protocol API router.")
    print("- Added Research Protocol to the dashboard Page type and navigation.")
    print("- Connected the Research Protocol page component.")
    print("- Updated the API release marker to 5.1.0.")
    print("No market data was downloaded; no paper or broker orders were created.")
    print("LIVE_TRADING_ENABLED remains hard-disabled.")


if __name__ == "__main__":
    main()
