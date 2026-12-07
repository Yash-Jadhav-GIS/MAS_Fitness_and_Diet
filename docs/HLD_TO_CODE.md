# HLD → Code: side-by-side traceability

This document places each HLD/LLD requirement next to the file that implements
it and the check that verifies it. Source of truth: `gym-context/HLD.md`
(HLD v1.1 + LLD v1.0). Path prefix `mfd/` below means `mas_fitness_diet/`.

## Part I — High-Level Design

| HLD section | Requirement (abridged) | Implementation | Verification |
|---|---|---|---|
| 1.1–1.2 / 15 | Profile in → one PDF out; 9 MVP steps | `mfd/app.py`, `mfd/application/controller.py`, `mfd/graph/workflow.py` | `tests/test_workflow.py` |
| 2.1 In scope | Streamlit, Pydantic, LangGraph, Groq, rules, parallel agents, ReportLab, in-memory PDF, logging | All packages under `mfd/` | `pytest` suite |
| 2.2 Out of scope | No auth/DB/history/RAG/specialist LLMs | No such modules exist | `git grep -i "postgres\|redis\|rag"` |
| 3 | Final stack + "Python for deterministic work" principle | `mfd/requirements.txt`; `mfd/services/calculations.py`, `safety_service.py`, `validation_service.py` | `tests/test_calculations.py`, `test_safety.py` |
| 4 / 4.1 | Streamlit presentation layer, progress, safe failures, download | `mfd/app.py` | Manual + `test_pdf.py` |
| 4.2 / 34 | Application layer: validate, eligibility, metrics, graph, typed response | `mfd/application/controller.py` (`generate_user_report`, `ReportResponse`) | `tests/test_workflow.py` |
| 4.3 / 31 | LangGraph orchestration, routing, parallel branches, bounded correction | `mfd/graph/workflow.py`, `edges.py`, `nodes.py` | `tests/test_workflow.py` |
| 4.4 | Analysis / nutrition / fitness / validation components; no specialist LLMs | `mfd/agents/*.py` | `tests/test_agents.py` |
| 4.5 | Deterministic metrics, hard constraints, structured validation | `mfd/services/calculations.py`, `safety_service.py`, `validation_service.py` | `test_calculations.py`, `test_safety.py` |
| 4.6 / 33 | ReportLab output layer, in-memory bytes | `mfd/services/report_builder.py`, `pdf_generator.py`, `mfd/templates/report_styles.py` | `tests/test_pdf.py` |
| 5.1 Personal info | Name, age, gender, location, height, weight | `mfd/schemas/user_profile.py` (`UserProfile`) | `tests/test_schemas.py` |
| 5.2 Health info | Conditions, allergies, medications, limitations, dietary restrictions | same | `test_schemas.py`, `test_safety.py` |
| 5.3 Fitness prefs | Goal, target weight, activity, workout preference, experience, days 1–7, duration enum | `UserProfile`, `WorkoutDuration` enum in `user_profile.py` | `test_schemas.py` |
| 5.4 Dietary prefs | Food/cuisine, meals 3–6, budget, foods to avoid | `UserProfile` | `test_schemas.py` |
| 6.1–6.6 | Agent responsibilities and flag-only specialist handling | `mfd/agents/*.py`, `mfd/prompts/*.py`, `mfd/services/safety_service.py` | `test_agents.py`, `test_safety.py` |
| 7.1–7.4 Workflow sequence, nodes, rules, retry policy | Entry → calculations → analysis → safety → parallel generation → aggregate → validate → correct → PDF | `mfd/graph/workflow.py`, `nodes.py`, `edges.py`; retries in `llm_service.py` + `edges.py` | `test_workflow.py` |
| 8 Data flow | App-side validation/age/metrics before graph; parallel LLM calls; PDF bytes back to UI | `controller.py` → `graph/workflow.py` → `app.py` | `test_workflow.py` |
| 9 PDF report design | Page 1 profile, page 2 nutrition, page 3 fitness + disclaimer; flow to extra pages | `services/pdf_generator.py` (`PageBreak`, flowing story), `report_builder.py` | `test_pdf.py` |
| 10 Error handling | Field errors, underage rejection, retries, safety stop, no stack traces | `mfd/utils/exceptions.py`, `controller.py`, `llm_service.py` | `test_workflow.py`, `test_schemas.py` |
| 11 Security/privacy | Keys in env/secrets, no PII logs, in-memory PDF, no persistence, disclaimer | `config/settings.py`, `services/llm_service.py`, `utils/logging_config.py`, `config/constants.py` (`DISCLAIMER`) | `.env` empty; `git grep -i "gsk_"` |
| 12 NFRs | Parallel agents, bounded retries, progress, modularity, no DB | `graph/workflow.py`, `services/llm_service.py`, `app.py` | full suite |
| 13 Deployment | Single Python app, no DB/Redis/vector store | `mfd/app.py`, `mfd/requirements.txt` | Streamlit Cloud guide in `README.md` |
| 14 / 39 Testing strategy | Functional, agent, safety, failure tests | `mfd/tests/*.py` | `pytest` |
| 15 Acceptance criteria 1–12 | End-to-end MVP behaviour | `controller.py` + `graph/workflow.py` + PDF | `tests/test_workflow.py` |
| 16 Roadmap | MVP v1.1 only; future items excluded | No future features implemented | repository review |
| 17 Key decisions | LangGraph, Groq, Pydantic, parallel, no DB/RAG, ReportLab, Streamlit, flag-only safety | `requirements.txt` + module layout | dependency list |

## Part II — Low-Level Design

| LLD section | Contract | Implementation | Verification |
|---|---|---|---|
| 19 Project structure | Proposed module tree | `mfd/` (canonical); see note below about empty legacy folders | directory listing |
| 20 Module responsibilities | Per-package duties | `__init__.py` docs + module docstrings | code review |
| 21 `UserProfile` schema | Fields, enums, validation rules, sanitization | `mfd/schemas/user_profile.py` | `test_schemas.py` |
| 22 Eligibility | `validate_eligibility()` raises `EligibilityError`, age check before LLM | `services/safety_service.py`, `application/controller.py` | `test_safety.py`, `test_workflow.py` |
| 23 Calculations | BMI, classify, BMR, TDEE, weight delta, metrics | `services/calculations.py` | `test_calculations.py` |
| 24 Shared state | `FitnessDietState` TypedDict, JSON-safe, no secrets | `graph/state.py` | `test_workflow.py` |
| 25 LLM service | Groq wrapper, structured parse, Pydantic validation, timeouts/backoff | `services/llm_service.py` | `test_agents.py` (fake client) |
| 26 Profile analysis | `ProfileAnalysis` output, no diagnosis | `agents/profile_agent.py`, `prompts/profile_prompt.py`, `schemas/profile_analysis.py` | `test_agents.py` |
| 27 Nutrition | Seven-day plan, nullable estimates, uncertainty | `agents/nutrition_agent.py`, `prompts/nutrition_prompt.py`, `schemas/nutrition.py` | `test_agents.py`, `test_safety.py` |
| 28 Fitness | Weekly schedule, rest days, sets/reps/rest | `agents/fitness_agent.py`, `prompts/fitness_prompt.py`, `schemas/fitness.py` | `test_agents.py` |
| 29 Safety | Standard / restricted / stop; rule catalogue; no diagnosis | `services/safety_service.py`, `schemas/safety.py` | `test_safety.py` |
| 30 Validation | Structural, nutrition, fitness, cross-component checks; semantic supplement | `services/validation_service.py`, `agents/validation_agent.py`, `prompts/validation_prompt.py`, `schemas/validation.py` | `test_safety.py`, `test_workflow.py` |
| 31 LangGraph | Nodes, edges, conditional routing, parallel execution, bounded loop | `graph/workflow.py`, `nodes.py`, `edges.py` | `test_workflow.py` |
| 32 Aggregator | Combine analysis, metrics, plans, safety notes; no invention | `graph/nodes.py` (`aggregator_node`), `services/report_builder.py` | `test_workflow.py` |
| 33 PDF | `ReportData`, `BytesIO`, flowing pages, verify non-empty | `services/report_builder.py`, `pdf_generator.py`, `templates/report_styles.py` | `test_pdf.py` |
| 34 Controller | Validate → eligibility → metrics → graph → typed response | `application/controller.py`, `ReportResponse` | `test_workflow.py` |
| 35 Streamlit UI | Three screens, form, progress, safe errors, download | `app.py` | manual smoke test |
| 36 Configuration | `.env.example`, startup validation, no keys in code/state/prompts | `config/settings.py`, `mfd/.env.example`, `.streamlit/secrets.example.toml` | key audit |
| 37 Exceptions | Nine named exception types, safe UI messages | `utils/exceptions.py` | controller tests |
| 38 Memory | BytesIO PDF, no persistence, per-request state | `graph/state.py`, `services/pdf_generator.py` | code review |
| 39 Tests | Unit, agent, integration, E2E with mocked Groq | `mfd/tests/` | `pytest` |
| 40 Definition of done | All 13 items | Whole repository | full suite |

## Decisions taken where the HLD left a choice open (§42)

| Open decision | Chosen implementation |
|---|---|
| Exact Groq model | `openai/gpt-oss-120b` as default via `GROQ_MODEL`; overridable in `.env`/secrets. Changed from Llama 3.3 70B because Llama moved to Groq's Enterprise tier in Aug 2026; gpt-oss is on the free tier |
| Token / temperature | Shared defaults: 4096 completion tokens, temperature 0.2, 60 s timeout; all configurable |
| Structured output method | Groq JSON mode + explicit Pydantic validation; markdown fences stripped; never assume valid JSON; schema-mismatched fields get bounded content retries (`MAX_CONTENT_RETRIES=2`) with value-free stricter instructions, separate from transport retries |
| Nutrition methodology | LLM drafts estimates; deterministic checks bound plausible targets; all estimates nullable and disclaimed |
| Safety rule catalogue | Explicit keyword sets in `services/safety_service.py` and `services/validation_service.py` |
| PDF branding | Reusable `ReportLab` styles in `templates/report_styles.py` |
| Input numeric bounds | Constants in `config/constants.py` (height 50–250 cm, current weight 20–400 kg, target weight positive ≤ 400 kg per §21.3, BMI categories, etc.) |
| `WorkoutDuration` enum values | `30_min`, `45_min`, `60_min`, `90_min` (HLD required an enum but did not list values) |
| Calculations order | Controller computes metrics before graph invocation (HLD §8 data flow); the graph also has a `calculations` node so it is self-contained |
| Semantic validation | Optional and non-fatal; deterministic validator is authoritative |
| Age rule location | Schema accepts ages 1–120; `validate_eligibility()` raises `EligibilityError` in the controller so underage requests get their dedicated rejection before any LLM call (HLD §22; §21.3's intent is preserved at the application boundary) |
| Cloud dependencies | Root `requirements.txt` includes `-r mas_fitness_diet/requirements.txt` so Streamlit Cloud finds them either way |

## Remaining or intentionally partial items

These are the only HLD items not implemented literally. Each is either a
documented design choice or a non-blocking differences; none affects the
acceptance criteria.

| HLD reference | Status | Detail |
|---|---|---|
| §7.2 `safety_router` node | Implemented as an **edge**, not a node | `graph/edges.py::route_after_safety` performs the same routing; no separate graph node was needed |
| §9 Page 1 "User profile" | Implemented | Full profile table added to page 1 in `services/pdf_generator.py` via `ReportData.profile_details` |
| §7.3 "Do not label a partial result complete" | Implemented | `ReportData.is_partial` and a "Partial plan" PDF title/note when one generation branch was skipped |
| §11 "Send only information necessary" | Implemented | `prompts/profile_subset()` projects minimal fields for nutrition and fitness agents; profile analysis still needs the full profile |
| §21.3 contradictory combinations | Implemented | `UserProfile.check_goal_target_consistency()` rejects weight-loss targets above current weight and weight-gain targets below it |
| §35 "Brief report summary" | Implemented | `ReportResponse.summary` shown in the UI after success |
| §12 "Provide workflow progress" / §4.1 | Implemented | `run_workflow(on_step=...)` streams node updates; `app.py` renders a staged progress bar |
| §10 "Do not expose stack traces in logs" | Implemented | Unexpected errors log only `exception=<type>`, never a traceback |
| §31.2 aggregation after one permitted branch | Implemented | Separate edges from each generation node to `aggregator` (no barrier deadlock); covered by a single-branch test |
| §11 profile-analysis prompt privacy | Implemented | `prompts/profile_subset()` also used by profile analysis; identity fields stay local |
| §9 "Relevant calculated metrics" | Implemented | PDF page 1 includes BMI, BMR/TDEE, activity factor, weight difference and goal label |
| §6.4 / §30.5 session duration | Implemented | Validation rejects generated sessions deviating more than 15 min from the selected duration |
| §29 / §30 allergen matching | Improved | Whole-term matching now handles plurals and ignores `...-free` phrases |
| §36 "Validate required settings at startup" | Intentional deviation | Validated lazily so the UI can render (and show a setup warning) without a key |
| §25 native structured outputs | Intentional deviation | JSON mode + Pydantic validation + bounded content retries; chosen in §42 and proven by tests |
| §7.4 / §31.3 retry budgets | Deliberate layering | Per-call content retries (≤2) handle malformed responses; graph correction attempts (≤2) handle semantic findings — both bounded, but worst-case calls can compound |
| §14 failure tests | Implemented | Groq unavailable, rate-limit retry, malformed JSON, schema mismatch, validation failure, PDF exception, form submission |
| §12 60–120 s benchmark | Not run | Stated as a target, not a requirement; no automated benchmark exists |
| §30 macro/calorie internal consistency | Partial | Plausible calorie bounds are checked; macro-to-calorie arithmetic consistency is not enforced |
| §30.6 cross-component consistency | Partial | Fixed contradiction-phrase list only; no deep semantic goal-support check beyond the validation agent |
| §21.3 missing vs explicitly negative data | Partial | Blank optional fields and explicit "none" are both stored as empty values; no tri-state tracking |
| §14 explicit parallel-concurrency assertion | Partial | Both branches are verified to execute, but no timing/concurrency assertion exists |

## Notes

- **Keys:** the tracked `.env` is empty. `mas_fitness_diet/.env.example` and
  `.streamlit/secrets.example.toml` contain placeholders only. Real keys belong
  in a local `.env` (git-ignored) or Streamlit Cloud secrets. `settings.py`
  prefers Streamlit secrets, then environment, then defaults.
- **Legacy empty folders:** `mas_fitness_diet-prompts/`, `mas_fitness_diet-tests/`
  and `mas_fitness_diet-utils/` at the repository root were pre-existing empty
  stubs with hyphens in their names (not importable Python packages). They were
  left untouched; the canonical `prompts/`, `tests/` and `utils/` packages live
  inside `mas_fitness_diet/`.
