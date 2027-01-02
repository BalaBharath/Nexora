# Nexora development and GitHub release workflow

## Local-first verification is mandatory

All feature work must be completed and verified locally before any GitHub write.

1. Start from the latest agreed `main` commit and record its SHA.
2. Implement the complete change locally. Do not commit or push intermediate, incomplete, or known-failing work.
3. Run focused tests for every changed service, API route, and integration.
4. Run the full backend test suite and dashboard production build.
5. Run syntax/type checks, inspect the full diff, verify the build manifest, and check that secrets, `.env`, `.data`, databases, `.venv`, `node_modules`, and generated data are excluded.
6. Fix every discovered failure and repeat the relevant checks.
7. Present the finished local changes, test output, and diff summary for the owner's review and approval.
8. Only after explicit approval, create one commit and push it to `main`.
9. Confirm that the GitHub Actions run for that exact commit completes successfully. Do not represent an unverified or failed run as a successful release.

## GitHub rules

- Never push directly while implementation or tests are still in progress.
- Never intentionally push a known-failing commit and repair it with a sequence of follow-up pushes.
- The preferred release is one verified commit to `main`, followed by a successful CI run.
- Do not create pull requests; the owner prefers direct-to-`main` release after local approval.
- If verification fails, keep the changes local, repair them, and rerun tests. Do not use GitHub as the test environment.

## Runtime data and credentials

`.data/`, `.env`, SQLite databases, broker credentials, downloaded market data, and other machine-specific runtime files are not required to implement or test source-level risk controls. Use isolated temporary test databases and fixtures. Never request, copy, or include private credentials in a source overlay.

## What counts as verification

A source-level syntax check is not a substitute for the full project test suite. Report separately which checks were actually executed, which were not available in the development environment, and which checks the owner must run on the local project before approval.
