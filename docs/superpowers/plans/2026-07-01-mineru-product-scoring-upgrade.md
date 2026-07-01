# MinerU Product Scoring Upgrade Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add competition-oriented product features that make MinerU parsing quality, evidence traceability, Agent recovery, and realistic test coverage visible and verifiable.

**Architecture:** Keep the existing AgentTools -> ValidationHarness -> report_builder -> frontend result page flow. Add small backend helper modules for MinerU quality profiling and Harness batch evaluation, then surface their outputs through the existing report schema and frontend `ActionCard` / evidence views.

**Tech Stack:** FastAPI/Pydantic backend, pytest, React/TypeScript, existing shadcn-style UI primitives, Markdown docs.

---

### Task 1: Realistic CDM Scenarios and Parser Tests

**Files:**
- Create: `backend/tests/fixtures/realistic_cdm_high_risk.txt`
- Create: `backend/tests/fixtures/realistic_cdm_low_quality_multisource.txt`
- Create: `backend/tests/test_realistic_cdm_scenarios.py`
- Modify: `backend/app/agent/tools.py`

- [ ] **Step 1: Write failing parser tests**

Add tests that use CDM-like operational text with narrative paragraphs, wrapped NORAD labels, units in km/m, covariance wording, and TLE blocks. The tests assert that regex extraction handles realistic formatting instead of relying on already-clean fields.

- [ ] **Step 2: Run focused test**

Run: `conda run -n Competition pytest backend/tests/test_realistic_cdm_scenarios.py -q`

Expected before implementation: at least one assertion fails because current extraction does not capture all realistic field variants and evidence quality fields.

- [ ] **Step 3: Extend extraction only where tests require it**

Update `_extract_cdm_from_text_regex` and field conversion to support the realistic forms in the fixtures without adding broad unrelated parsing behavior.

- [ ] **Step 4: Verify green**

Run the same focused test and confirm it passes.

### Task 2: MinerU Quality Profile and Agent Recovery Summary

**Files:**
- Create: `backend/app/agent/mineru_quality.py`
- Create: `backend/tests/test_mineru_quality_profile.py`
- Modify: `backend/app/agent/tools.py`
- Modify: `backend/app/agent/report_builder.py`
- Modify: `backend/app/schemas/task.py`
- Modify: `frontend/src/types/task.ts`

- [ ] **Step 1: Write failing quality tests**

Tests require a `mineru_quality` object with pipeline attempts, fallback level, field coverage, evidence coverage, parse completeness, and human-readable recovery summary.

- [ ] **Step 2: Run focused test**

Run: `conda run -n Competition pytest backend/tests/test_mineru_quality_profile.py -q`

Expected before implementation: import or key assertions fail because no quality profile exists.

- [ ] **Step 3: Implement minimal quality profiler**

Add a pure helper that scores available parse metadata and extracted `cdm_clean` fields. Wire it into `parse_document`, `recommend_action`, and report markdown.

- [ ] **Step 4: Verify green**

Run the focused quality test and confirm it passes.

### Task 3: Harness Batch Evaluation and Evidence Chain

**Files:**
- Create: `backend/app/agent/harness_evaluator.py`
- Create: `backend/tests/test_harness_batch_evaluation.py`
- Modify: `backend/app/agent/report_builder.py`
- Modify: `backend/app/agent/validation_harness.py`

- [ ] **Step 1: Write failing batch evaluation tests**

Tests require aggregate metrics: total cases, passed/partial/conflict/degraded counts, executed check rate, conflict rate, and missing data rate.

- [ ] **Step 2: Run focused test**

Run: `conda run -n Competition pytest backend/tests/test_harness_batch_evaluation.py -q`

Expected before implementation: module import fails.

- [ ] **Step 3: Implement pure batch evaluator**

Add a deterministic evaluator that accepts existing Harness report dictionaries. Add report markdown lines that connect fields, rules, and Harness status.

- [ ] **Step 4: Verify green**

Run the focused batch evaluation test and confirm it passes.

### Task 4: Frontend Visibility for Competition Scoring

**Files:**
- Modify: `frontend/src/components/ActionCard.tsx`
- Modify: `frontend/src/components/EvidencePanel.tsx`
- Modify: `frontend/src/pages/TaskResult.tsx`
- Modify: `frontend/src/types/task.ts`

- [ ] **Step 1: Add TypeScript-facing display for new backend data**

Expose MinerU quality, Skill/Harness checks, recovery path, and evidence coverage in existing panels. Keep the UI dense and operational rather than decorative.

- [ ] **Step 2: Run frontend build**

Run: `conda run -n Competition npm run build` in `frontend`.

Expected: TypeScript and Vite build succeed.

### Task 5: Docs and Final Verification

**Files:**
- Modify: `docs/Skill-Harness产品化改造.md`
- Modify: `docs/PPT详细设计_产品化版.md`

- [ ] **Step 1: Update docs with scoring-rule mapping**

Add product improvements, realistic test evidence, MinerU quality profile, recovery flow, and open-source reusable recipe language.

- [ ] **Step 2: Run full backend and frontend verification**

Run backend tests: `conda run -n Competition pytest backend/tests -q`

Run frontend build: `conda run -n Competition npm run build`

Expected: backend tests pass except optional skips for missing `sgp4`; frontend build exits 0.

- [ ] **Step 3: Commit**

Commit all changes with message: `feat: add mineru scoring visibility and realistic tests`.
