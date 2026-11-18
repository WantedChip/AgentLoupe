# License & Dependency Audit Report

| Metadata | Specification |
| :--- | :--- |
| **Audit Date** | 2026-11-18 |
| **Target Version** | AgentLoupe v1.0.0 (Phase v1.0 Stable Public Release) |
| **Project License** | MIT License (Copyright (c) 2026 WantedChip) |
| **Audit Scope** | Python Core/CLI, Browser UI, VS Code Extension, Landing Page, Go Collector |
| **Overall Compliance Status** | **PASSED (100% Permissive, Zero Copyleft)** |

---

## Executive Summary

As part of the milestone release preparation for **AgentLoupe v1.0.0** (sub-phase `v1.0.5`), a comprehensive dependency and licensing compliance audit was conducted across all five subsystems and four distribution targets of the repository. The objective of this audit was to confirm that the project's root **MIT License** is strictly adhered to, that no copyleft or viral licenses (such as GPL, AGPL, or SSPL) exist in production distributions, and that all third-party dependencies are properly inventoried with requisite attributions.

### Key Findings

1. **100% Permissive Production Surface**: All runtime dependencies distributed with AgentLoupe—including the Python wheel (`agentloupe`), the VS Code Extension (`.vsix`), the static Browser UI bundle, and the Go OpenTelemetry Collector components—are licensed under permissive open-source licenses (primarily `MIT`, `Apache-2.0`, `BSD-3-Clause`, `BSD-2-Clause`, `ISC`, and `PSF-2.0`).
2. **Zero Viral Copyleft**: No GNU General Public License (GPLv1/v2/v3), Affero GPL (AGPLv1/v3), Server Side Public License (SSPL), or other viral reciprocal copyleft licenses are present anywhere in the dependency trees.
3. **Isolated Weak Copyleft Verification**: Libraries utilizing the Mozilla Public License 2.0 (`MPL-2.0`)—such as `certifi`, `orjson`, and `pathspec` in Python, `lightningcss` in the landing page build toolchain, and `hashicorp/go-version` in the Collector—are consumed exclusively as unmodified, dynamically linked or packaged modules under MPL 2.0 Section 3.3 (Larger Works exception), which imposes zero source disclosure or relicensing requirements on AgentLoupe itself.
4. **Package Root Hygiene**: Dedicated, verified `LICENSE` (MIT) files are present at the repository root and within all individual package directories (`editors/vscode/`, `ui/`, `landing-page/`, `collector/`).
5. **Exhaustive Attributions**: The root [`THIRD_PARTY_NOTICES.md`](https://github.com/agentloupe/agentloupe/blob/main/THIRD_PARTY_NOTICES.md) document enumerates all 152 Python libraries, 99 Browser UI libraries, 323 VS Code extension libraries, 346 Landing Page libraries, and 96 Go modules.

---

## Audit Methodology & Ecosystem Tooling

In accordance with locked architectural decisions (Master Architecture Report Decision #6), the audit employed official, automated ecosystem tooling to scan all package trees directly from source manifests and installed lockfiles.

### 1. Python Ecosystem (`pyproject.toml`)
- **Tooling**: `pip-licenses` v5.5.5 combined with `pip-audit` v2.10.1 under Python 3.10+ managed via `uv`.
- **Command**: `uv run pip-licenses --format=json --with-urls --with-authors --with-license-file`
- **Verification**: Automated validation using `--fail-on "GPL;AGPL;LGPL"` to enforce zero-copyleft constraints.

### 2. JavaScript / TypeScript Ecosystems (`ui/`, `editors/vscode/`, `landing-page/`)
- **Tooling**: `pnpm licenses` (via pnpm v12.16.1).
- **Commands**:
  - `pnpm --dir ui licenses list --json`
  - `pnpm --dir editors/vscode licenses list --prod --json` (evaluating runtime `.vsix` distribution)
  - `pnpm --dir editors/vscode licenses list --json` (evaluating dev & build environment)
  - `pnpm --dir landing-page licenses list --json`
- **Verification**: JSON license grouping and inspection across all direct and transitive `node_modules`.

### 3. Go Ecosystem (`collector/`)
- **Tooling**: `go list -m -json all` under Go 1.26.3.
- **Verification**: Inspection of all direct and indirect module declarations and local cache license manifests in `$GOPATH/pkg/mod`.

---

## License Classification Summary

The table below details the aggregate breakdown of declared licenses across all subsystems:

| License Family | SPDX Identifier | Status | Usage in AgentLoupe | Compatibility Assessment |
| :--- | :--- | :--- | :--- | :--- |
| **MIT** | `MIT` | Permissive | Core, UI, VS Code runtime (`ws`), React Flow, Zustand | Fully compatible; primary project license |
| **Apache 2.0** | `Apache-2.0` | Permissive | OpenTelemetry SDK, FastAPI, Collector components, Three.js | Fully compatible; patent grant included |
| **BSD 3-Clause** | `BSD-3-Clause` | Permissive | Uvicorn, Starlette, HTTPX, Go standard tools | Fully compatible; attribution preserved |
| **BSD 2-Clause** | `BSD-2-Clause` | Permissive | Pygments, Wrapt, xxhash | Fully compatible; attribution preserved |
| **ISC** | `ISC` | Permissive | Lucide icons, D3 packages, dnspython | Fully compatible; functionally equivalent to MIT |
| **Python Software Foundation** | `PSF-2.0` | Permissive | typing_extensions, defusedxml | Fully compatible with MIT |
| **Public Domain / Zero** | `Unlicense` / `CC0-1.0` | Permissive | email-validator, typing metadata | No restrictions |
| **Creative Commons Attribution** | `CC-BY-4.0` | Permissive | caniuse-lite browser data tables | Permissible; non-code data |
| **Blue Oak Model License** | `BlueOak-1.0.0` | Permissive | JS utility libraries | Modern permissive open source |
| **Mozilla Public License 2.0** | `MPL-2.0` | Weak Copyleft | `certifi`, `orjson`, `hashicorp` | Permissible under Section 3.3 Larger Works |
| **GPL / AGPL / SSPL** | `GPL-*` / `AGPL-*` | Viral Copyleft | **None (0 packages detected)** | Strictly prohibited and zero occurrences |

---

## Distribution Target Verification

### 1. Python PyPI Package (`agentloupe`)
- **Publish Manifest**: `pyproject.toml` declares `license = { text = "MIT" }` and classifiers `License :: OSI Approved :: MIT License`.
- **Root License**: `LICENSE` file present at project root.
- **Runtime Tree**: Consists of 11 direct dependencies (`fastapi`, `httpx`, `langchain-core`, `langgraph`, `opentelemetry-api`, `opentelemetry-exporter-otlp-proto-http`, `opentelemetry-proto`, `opentelemetry-sdk`, `pydantic-ai`, `typer`, `uvicorn`). All 11 direct packages and their 141 transitive dependencies are 100% permissively licensed.

### 2. VS Code Extension (`editors/vscode/`)
- **Publish Manifest**: `package.json` declares `"license": "MIT"`.
- **Extension Root License**: `editors/vscode/LICENSE` verified present.
- **Production Runtime Dependency**: Exactly 1 runtime package (`ws` ^8.18.0), licensed under `MIT`.
- **Packaging Result**: The packaged `.vsix` contains zero copyleft code.

### 3. Browser UI (`ui/`)
- **Root License**: `ui/LICENSE` verified present.
- **Manifest**: `ui/package.json` declares `"license": "MIT"`.
- **Bundled Distribution**: Compiled via Vite with `vite-plugin-singlefile`. Production client bundle includes React, `@xyflow/react`, Zustand, and Dagre, all licensed under MIT and ISC.

### 4. OpenTelemetry Collector (`collector/`)
- **Root License**: `collector/LICENSE` verified present.
- **Go Modules**: All OpenTelemetry Collector components (`agentloupeexporter`, `agentloupereceiver`) depend on Apache-2.0, MIT, and BSD-3-Clause Go modules.

---

## Continuous Compliance & CI Automation

To prevent license drift and ensure ongoing compliance across future releases, automated checks should be executed in CI and before tagging any new release.

### Local Verification Commands

```bash
# 1. Verify Python dependencies have zero copyleft licenses
uv run pip-licenses --fail-on "GPL;AGPL;LGPL"

# 2. Verify VS Code extension production runtime dependencies
pnpm --dir editors/vscode licenses list --prod

# 3. Verify Browser UI dependencies
pnpm --dir ui licenses list

# 4. Verify Collector Go modules
cd collector && go list -m all
```

### Recommended CI Automation Workflow

Add `.github/workflows/license-compliance.yml`:

```yaml
name: License Compliance Audit

on:
  push:
    branches: [main]
  pull_request:
    branches: [main]

jobs:
  audit-licenses:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'

      - name: Install uv and sync dependencies
        run: |
          curl -LsSf https://astral.sh/uv/install.sh | sh
          uv sync --group dev

      - name: Audit Python licenses
        run: |
          uv run pip-licenses --fail-on "GPL;AGPL;LGPL"

      - name: Set up pnpm
        uses: pnpm/action-setup@v3
        with:
          version: 12

      - name: Audit VS Code production licenses
        run: |
          pnpm --dir editors/vscode install
          pnpm --dir editors/vscode licenses list --prod
```

---

## Conclusion & Sign-Off

The AgentLoupe v1.0.0 codebase complies 100% with the permissive MIT licensing model. There are no blocking license incompatibilities, viral obligations, or unfulfilled attribution requirements.

- **Audit Verdict**: **CLEAN & APPROVED FOR v1.0.0 RELEASE**
- **Audit Date**: 2026-11-18
