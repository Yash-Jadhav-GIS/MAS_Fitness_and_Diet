# MVP Polish — Improvement Plan

**Status:** plan only (no code changed). Prepared 2026-12-07.
**Scope:** polish the existing stateless Streamlit/LangGraph PDF planner.
**Non-goals:** user accounts/history (v1.2), RAG (v1.3), progress tracking (v1.4),
trainer dashboard (v2.0), mobile (v2.1), any database, auth, or new infrastructure.

## Baseline evidence

- `pytest mas_fitness_diet/tests -q` -> **78 passed** (17 third-party deprecation warnings).
- Working tree clean; no code changed for this plan.
- HLD already marks four areas partial: macro/calorie arithmetic consistency,
  deep cross-component goal support, tri-state "missing vs explicitly none", and
  an explicit parallel-execution assertion (`docs/HLD_TO_CODE.md` §Remaining items).
- Tested versions installed: streamlit 1.68.0, langgraph 1.2.25, langchain-core
  1.9.1, groq 1.7.0, pydantic 2.14.4, python-dotenv 1.2.4, reportlab 5.1.3,
  pytest 9.2.0, langsmith 0.16.9. `requirements.txt` uses `>=` for all of them.

## Priority 0 — correctness, safety, privacy (do first)

### P0.1 Correction feedback can be sent to the wrong agent

- **Finding:** `services/validation_service.py::split_feedback_by_agent` routes
  every `unsupported_claim` error to the nutrition branch. A claim made by the
  fitness agent is therefore "corrected" by regenerating meals instead. The
  `missing_professional_review_note` error matches neither branch, so both
  agents are regenerated even when only one is at fault. Cross-component errors
  (`goal_contradiction`) have no owner by design and regenerate both.
- **Change:** tag findings with an owning branch at creation time (e.g. emit
  ` nutrition:…` / ` fitness:…` prefixes or add a `failed_checks`-based router),
  and keep a single explicit "both" bucket for genuine cross-component errors.
  Update `graph/nodes.py` to consume the new routing.
- **Tests:** new `tests/test_validation_service.py` covering every error prefix,
  including a claim originating in the fitness plan; keep the existing
  end-to-end correction test green.
- **Files:** `services/validation_service.py`, `graph/nodes.py`, new test file.

### P0.2 PDF tables overflow the printable page width

- **Finding:** `templates/report_styles.py::AVAILABLE_WIDTH = 523`, but A4 with
  18 mm side margins leaves **493.2 pt** (595.3 − 102.0). Both the nutrition and
  workout tables use widths summing to **523 pt**, so they run ~30 pt past the
  right margin. Existing PDF tests only assert `%PDF` bytes, so this is invisible.
- **Change:** derive `AVAILABLE_WIDTH` from page size and margins, and scale the
  hard-coded column widths to that value (or express them as fractions).
- **Tests:** assert table width <= usable width for both tables; render a report
  with long meal/exercise text and check the PDF still builds and stays in bounds.
- **Files:** `templates/report_styles.py`, `services/pdf_generator.py`, `tests/test_pdf.py`.

### P0.3 Local `.env` contradicts the documented "empty key file" state

- **Finding:** the repo-root `.env` contains a real-looking `gsk_…` key. It is
  git-ignored and **not tracked** (verified with `git check-ignore` and
  `git ls-files`), so nothing is currently committed. README and
  `docs/HLD_TO_CODE.md` still say a tracked `.env` is empty.
- **Change (no key value will be printed or committed):** confirm ownership with
  the user; replace the local file with placeholders or remove it; correct the
  docs to say "no `.env` is tracked; any local `.env` is ignored". Add a
  pre-publish check that scans **tracked** files for key prefixes before pushing.
- **Tests/docs:** README, `mas_fitness_diet/.env.example`, `docs/HLD_TO_CODE.md`.

### P0.4 Decide whether LLM output may trigger a hard safety stop

- **Finding:** `services/safety_service.py::assess_safety` includes model-produced
  `analysis.safety_flags` in the keyword scan, and `recommendation_scope == "stop"`
  stops generation before any plan is produced. The HLD states that all hard
  safety decisions are deterministic and the LLM only enriches rules. Current
  behaviour is conservative (a false stop is safe), so this is a **decision**, not
  an automatic fix.
- **Options:** (a) keep as-is and document the deviation, or (b) restrict model
  flags to a controlled vocabulary and let them escalate only to
  `restricted`/professional review, with stops requiring user-supplied text.
- **Impact:** option (b) requires deliberately updating
  `tests/test_safety.py::test_analysis_flags_can_escalate`.
- **Files:** `services/safety_service.py`, `docs/HLD_TO_CODE.md`, safety tests.

## Priority 1 — reliability and cost (after P0)

### P1.1 Rate-limit backoff respects `Retry-After` and adds jitter

- **Finding:** `services/llm_service.py::_request_with_transport_retries` uses
  plain exponential backoff (2, 4, 8, 16 s) and ignores provider `Retry-After`.
  README notes a tightening of Groq free-tier limits to 10 req/min and
  100 req/day on 2026-12-14 — one week away.
- **Change:** read `Retry-After` from the exception/response when available,
  add small jitter, cap total wait, and inject `sleep` for testability.
- **Tests:** fake 429 with/without `Retry-After`; assert delays and the final
  `LLM_UNAVAILABLE` error without real sleeping.
- **Files:** `services/llm_service.py`, `tests/test_agents.py`.

### P1.2 Avoid masking SDK errors in the `max_tokens` fallback

- **Finding:** `_request_completion` catches **any** `TypeError` and retries with
  the legacy `max_tokens` argument, which can hide unrelated bugs and double a
  bad request.
- **Change:** detect only the unsupported-keyword case (inspect signature or
  match the specific message) and re-raise everything else.
- **Tests:** one fake client that rejects `max_completion_tokens`, one that
  raises a genuine `TypeError` and must not be retried.
- **Files:** `services/llm_service.py`, `tests/test_agents.py`.

### P1.3 Make the semantic-validation call optional

- **Finding:** every successful run makes four LLM calls (profile, nutrition,
  fitness, semantic validation), plus up to two regenerations per correction loop.
  Semantic findings are non-fatal and deterministic checks are authoritative
  (`docs/HLD_TO_CODE.md`), so on a tight free tier this is a large cost/latency
  lever.
- **Change:** add `ENABLE_SEMANTIC_VALIDATION` (default **true**) to settings and
  `.env.example`; skip the semantic call when false while keeping deterministic
  validation, safety stops and correction loops unchanged.
- **Tests:** disabled -> semantic agent absent from call log, plan still valid;
  enabled -> unchanged behaviour.
- **Files:** `config/settings.py`, `graph/nodes.py`, `config/constants.py`,
  `.env.example`, `tests/test_workflow.py`.

### P1.4 Clear stale retry cause in `generate_structured`

- **Finding:** `last_validation` is not reset when a later attempt fails with a
  different error type, so the final exception can be chained to an outdated
  `ValidationError`. Low impact, one-line fix bundled with P1.1–P1.2.
- **Files:** `services/llm_service.py`, `tests/test_agents.py`.

## Priority 2 — UX and report quality (after P1)

### P2.1 Clearer generation feedback in Streamlit

- **Finding:** `app.py` shows only a progress bar; the first LLM call can take
  10–30 s with no visible activity. Form hints do not explain the age-18 rule or
  why a target weight equal to current weight is rejected for weight-loss goals.
- **Change:** use `st.status`/spinner with per-step labels and elapsed time;
  add inline hints for the two rules above; keep error codes but pair them with
  a friendly retry hint; keep the stale-controller `TypeError` fallback.
- **Tests:** extend `tests/test_app_smoke.py` (renders, form submits, no exception).
- **Files:** `mas_fitness_diet/app.py`.

### P2.2 Better PDF layout

- **Finding:** unconditional `PageBreak`s force a three-page document even when
  sections are short; footer has no page number; `generated_at` has no timezone
  label. (Width overflow is handled in P0.2.)
- **Change:** break only when needed, add a small footer with "Page n of m" and
  the disclaimer reference, label the timestamp as local time.
- **Tests:** PDF builds for full, partial and minimal reports; text extraction
  or byte checks confirm the footer and no empty pages.
- **Files:** `services/pdf_generator.py`, `tests/test_pdf.py`.

### P2.3 Close two HLD partials deterministically

- **Finding:** `docs/HLD_TO_CODE.md` marks macro-to-calorie arithmetic and deep
  cross-component goal support as partial; only calorie bounds and a fixed
  contradiction-phrase list are checked.
- **Change:** when all four macro values are present, check 4/9/4 kcal-per-gram
  totals against the calorie target within a tolerant band (e.g. ±25%) and emit
  a retryable finding; add a small, explicit goal-support check for the other
  two documented goal/plan combinations. Skip checks when values are `null`
  rather than guessing. Keep findings value-free in logs.
- **Tests:** consistent/inconsistent macro sets, null macros, each goal, and a
  correction-loop case.
- **Files:** `services/validation_service.py`, `tests/test_validation_service.py`.

### P2.4 Trim prompt/agent dead weight

- **Finding:** `run_nutrition_generation` and `run_fitness_generation` accept a
  `safety` argument that is never used (the derived `safety_guidance` is used).
- **Change:** either use it for an explicit final instruction or remove the
  parameter; keep the existing minimal-field projection tests green.
- **Files:** `agents/nutrition_agent.py`, `agents/fitness_agent.py`, `tests/test_agents.py`.

## Priority 3 — tooling and repo hygiene (last)

### P3.1 Remove tracked zero-byte stub files

- **Finding:** `mas_fitness_diet-prompts/`, `mas_fitness_diet-tests/`, and
  `mas_fitness_diet-utils/` contain 12 tracked **0-byte** files at the repo root,
  duplicating canonical package names with hyphens (not importable).
- **Change:** delete them (after confirming nothing external references them) and
  update the "Legacy empty folders" note in `docs/HLD_TO_CODE.md`.
- **Files:** those three directories, `docs/HLD_TO_CODE.md`.

### P3.2 Pin tested dependency versions and add a coverage floor

- **Finding:** `requirements.txt` says versions are "installed and tested" but
  uses `>=`; a future Streamlit/LangGraph release can silently break the app.
  No coverage tooling is configured.
- **Change:** pin the nine tested versions listed in Baseline (keep transitive
  dependencies unpinned), add `pytest-cov` to a dev requirements file, and set a
  coverage floor for the critical modules (`validation_service`, `llm_service`,
  `safety_service`, `controller`).
- **Files:** `requirements.txt`, new `requirements-dev.txt`, tests config.

### P3.3 Add the outstanding concurrency assertion

- **Finding:** `docs/HLD_TO_CODE.md` notes both generation branches are verified
  to run, but not that they run in parallel.
- **Change:** timestamp fake-LLM calls for nutrition and fitness and assert their
  windows overlap; keep timing-tolerant (no wall-clock threshold).
- **Files:** `tests/test_workflow.py`, `docs/HLD_TO_CODE.md`.

## Sequenced delivery

| Phase | Items | Exit condition |
|---|---|---|
| 1 | P0.1–P0.3 | Routing tests, PDF width test, docs/`.env` hygiene, full suite green |
| 2 | P0.4 decision + P1.1–P1.4 | Backoff tests, optional semantic flag, full suite green |
| 3 | P2.1–P2.4 | UI smoke tests, PDF layout tests, new validation tests |
| 4 | P3.1–P3.3 | Clean repo, pinned deps, coverage floor, docs synced |

Every phase stays stateless: no DB, no accounts, no new services. Each phase
ends with `pytest mas_fitness_diet/tests -q` and an update to
`docs/HLD_TO_CODE.md` where behaviour or documented status changes.

## Acceptance criteria for the whole polish pass

- All tests pass (target: >= 95, up from 78) with no network or API key required.
- No real key appears in any tracked file; docs match the actual local setup.
- PDF tables stay inside the printable area for full and partial reports.
- Every validator finding is routed to the correct regeneration branch or to an
  explicit "both" bucket, with unit tests.
- Semantic validation can be disabled without weakening deterministic safety.
- No new infrastructure, persistence, or authentication.

## Decisions needed before implementation

1. **P0.3:** should the existing local `.env` key be replaced with placeholders
   or removed entirely? (It is ignored by git; no key value will be printed.)
2. **P0.4:** keep LLM-triggered safety stops (current, conservative) or require
   stops to come only from user-supplied text?
3. **P3.1:** confirm the 12 empty root-level stub files can be deleted.
4. **P1.3:** confirm the semantic-validation flag should default to **true**.
