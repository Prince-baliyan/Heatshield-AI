# PRD Remaining Work — HeatShield-AI

## 1. Audit purpose, scope and method

This document tracks outstanding work required to make the implementation fully compliant with the original PRD (`docs/PRD.md`), in dependency order. It separates **mandatory PRD gaps** from **optional future enhancements not required by the PRD**.

**Source of truth for gaps:** `docs/PRD_GAP_ANALYSIS.md` and `docs/PRD_COMPLIANCE_MATRIX.md`.

**Current status:** 16 PASS, 2 PARTIAL, 0 FAIL, 0 NOT IMPLEMENTED → ≈ 94.4% weighted implementation completion. There are **no critical PRD gaps** (no requirement is completely missing or failing); UI-001 and UI-002 remain partial.

**TASK-01 (FR-001) was implemented and verified:** active cities are listed only when at least one area passes the existing readiness rule; city coverage metadata is returned; all-area diagnostics and demo/historical candidate labels are preserved. No schema change or migration was required.

---

## 2. Critical PRD gaps

**None.**

All 11 functional requirements (FR-001…FR-011), including both stretch features (FR-010 comparison and FR-011 area-summary export), are PASS. No requirement is completely missing or failing.

---

## 3. Completed tasks

### TASK-01 — FR-001: City-level coverage gating — COMPLETE

| Field | Detail |
|---|---|
| **Requirement** | FR-001 (P0) — supported locations must have known required-data coverage. |
| **Implementation** | `/api/v1/cities/` filters active cities before pagination using the existing `compute_area_readiness` result per area. Each returned city includes `coverage.status`, `ready_area_count`, `total_area_count`, and `required_indicators`. `/api/v1/areas/` still exposes all areas under active cities for diagnostics. |
| **Frontend compatibility** | Locations and dashboard summaries consume coverage metadata while diagnostics remain based on the independent area endpoint. Meerut demo-only and historical candidates are labelled and are not represented as current coverage. |
| **Database changes** | None; no model fields or migrations. |
| **Verification** | Full backend suite: 230 tests run (228 passed, 2 skipped) on an isolated SQLite test database; Django system checks passed. City app tests: 53 passed, including a fixed 3-query test for both 1-area and 13-area fixtures. Frontend component suite: 14 passed; TypeScript typecheck and production build passed. |
| **Status** | **PASS** |

### TASK-05 — FR-011: Area Summary Export — COMPLETE

| Field | Detail |
|---|---|
| **Requirement** | FR-011 (P1 stretch) — export a simple area summary. |
| **Implementation** | Added authenticated `GET /api/v1/areas/{area_id}/export/?format=csv|html` (CSV default), separate from existing assessment-run exports. The export includes area/city identity, readiness and city coverage context, required-indicator availability, freshness, missing/invalid/stale indicators, provenance, data classifications, generation time, and explicit limitations. It does not expose raw measurements or invent a risk score. |
| **Frontend integration** | Locations page offers CSV and HTML download actions with loading, error, success, and disabled states. Assessment-run export actions are unchanged. |
| **Authorization and data handling** | Any authenticated user can export; anonymous access receives `401`. Missing areas and areas in inactive cities receive `404`. Illustrative data is labelled and does not qualify as observed or readiness-eligible data. |
| **Database changes** | None; no model changes or migrations. |
| **Verification** | Cities app: 61 tests passed, including export output, statuses, auth, invalid/missing cases, CSV formula safety, and a 3-query bound. Existing assessment export regression tests: 8 passed. Frontend: 29 tests passed; typecheck and production build passed. |
| **Status** | **PASS** |

---

## 4. Medium-priority PRD gaps

### TASK-02 — UI-001: Demo performance / load verification

| Field | Detail |
|---|---|
| **Task ID** | TASK-02 |
| **Requirement ID** | UI-001 (NFR) — Responsive demo performance. |
| **Task title** | Add performance/load verification and a demo performance acceptance target |
| **Detailed implementation scope** | The PRD non-functional requirements include "responsive demo performance." The responsive **layout** is implemented (Tailwind `sm:`/`md:`/`lg:`), but there is no performance/load testing, no performance budget, and no measured demo-performance target. Add verification that demo interactions complete acceptably. |
| **Backend changes required** | None. |
| **Frontend changes required** | Add a frontend performance/load test suite (e.g. navigation/render timing, LCP proxy, or instrument the existing EDE browser audit to capture timings). |
| **Database changes required** | None. |
| **Tests required** | New frontend performance test(s); define and record a demo performance acceptance target (e.g. page-ready and assessment-creation timings under a threshold). |
| **Dependencies** | None (test tooling to be selected/added). |
| **Priority** | Medium |
| **Complexity** | Medium |
| **Acceptance criteria** | A performance test suite exists in the repository; demo key interactions (locations load, assessment create) meet the defined acceptance target; the target is documented. |

---

## 5. Low-priority improvements (PRD-related aspect-level)

These are not blocking gaps but close the remaining evidence gaps noted in the audit.

### TASK-03 — UI-002: Automated contrast-ratio verification

| Field | Detail |
|---|---|
| **Task ID** | TASK-03 |
| **Requirement ID** | UI-002 (NFR) — Readable contrast and labelled controls. |
| **Task title** | Add automated contrast-ratio / accessibility check |
| **Scope** | Controls are labelled and markup is present, but contrast ratios are not programmatically verified. Add an accessibility/contrast check (e.g. axe-core or similar) to CI. |
| **Frontend changes required** | Add a11y test tooling and a contrast-ratio test for key controls. |
| **Tests required** | Contrast/accessibility assertions in the frontend test suite. |
| **Priority** | Low |
| **Complexity** | Small |
| **Acceptance criteria** | Automated contrast-ratio check runs in CI and passes for key UI controls. |

### TASK-04 — SEC-001: Automated secret-scan / env-absence check

| Field | Detail |
|---|---|
| **Task ID** | TASK-04 |
| **Requirement ID** | SEC-001 (NFR) — Secrets outside source control. |
| **Task title** | Add CI secret detection to assert no secrets are committed |
| **Scope** | Configuration reads secrets from env and `.env` is gitignored (`.env.example` uses placeholders), but no automated test/secret scan asserts absence of committed secrets. Add a secret-detection step (e.g. gitleaks/trufflehog or a commit hook) to CI. Note: `.env.save` (untracked, mode 600) may hold real credentials — it is outside source control but was not read or audited during this read-only audit. |
| **Tests required** | CI secret-scan job / pre-commit hook asserting no high-entropy secrets or known-secret patterns in tracked files. |
| **Priority** | Low |
| **Complexity** | Small |
| **Acceptance criteria** | Secret scanning is configured in CI and passes on the tracked repository content. |

---

## 6. Optional future enhancements (NOT required by the PRD)

The following are **not PRD obligations**. They are listed separately and must not be conflated with mandatory PRD work. They correspond to PRD P2 / "out of scope" items and capabilities the implementation already provides beyond the PRD.

| Enhancement | PRD basis | Notes |
|---|---|---|
| Additional cities/areas beyond Meerut | P2 ("additional cities") | Not required for the single-area MVP demo. |
| Scheduled refresh / automated ingestion | P2 ("scheduled refresh"); out of scope ("real-time ingestion from every provider") | Not required; current data is manual/demo. |
| Advanced scenario / what-if simulation | P2 ("advanced scenario simulation") | Not required; demo scenarios exist only as illustrative provider samples. |
| ML-based prediction | Out of scope ("trained ML prediction without suitable labelled data and evaluation") | Explicitly not part of the MVP. |
| Ward-level polygons / geometry | Deferred (DATA_DICTIONARY §1: geometry deferred for MVP) | Not required; representative points satisfy FR-003. |
| Richer indicator filters | P1 ("richer filters") | Not required for P0. |
| Additional indicator catalogue beyond temperature/humidity | Candidate indicators in DATA_DICTIONARY are TO_VALIDATE | Not required; scoring uses the two configured weather indicators. |

---

## 7. Dependency order and summary

1. **TASK-02** (UI-001 performance verification) — independent; add test tooling and acceptance target.
2. **TASK-03** (UI-002 contrast) — independent; low effort.
3. **TASK-04** (SEC-001 secret scan) — optional improvement; low effort.

**Mandatory PRD remaining work:** TASK-02 (UI-001) and TASK-03 (UI-002) — 2 tasks to reach 100% PASS. TASK-04 (SEC-001 secret scan) is a low-priority improvement; SEC-001 is already PASS based on configuration inspection.

**Low-priority PRD-related improvements:** TASK-03 and TASK-04.

**Optional future enhancements:** listed in Section 6 (not PRD-required; do not block PRD completion).

After TASK-02 and TASK-03 are complete and verified, all 18 PRD requirements would be PASS, yielding 100% PRD implementation completion.

---
*End of remaining work document. TASK-01 and TASK-05 implementation and verification are complete; TASK-02 through TASK-04 remain as described above.*
