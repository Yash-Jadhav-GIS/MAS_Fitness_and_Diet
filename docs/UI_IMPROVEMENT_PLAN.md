# Streamlit UI Beautify — Implementation Plan

**Status:** plan only. No code, config, dependency, or test files were changed.
**Prepared:** 2026-12-07.
**Source:** `gym-context/ui_imp.md` ("MAS Streamlit UI: Beautify Guide").
**Target:** `mas_fitness_diet/app.py` (single-page Streamlit app) + `.streamlit/config.toml`.

This plan converts the guide into an executable, verified sequence. Where the guide
conflicts with the current code, the conflict is recorded as a **decision** below —
no choice is made silently.

---

## 1. Decisions needed before coding (blocking)

| # | Conflict / ambiguity | Evidence in current code | Options | Recommendation |
|---|---|---|---|---|
| **D1** | Guide §1 says `#1F6F5C` is "the same primary color as the PDF". It is not. | `templates/report_styles.py:25,44,86,87` and `.streamlit/config.toml:2` both use `#13505B`. | (a) Keep `#13505B` in UI so UI and PDF stay consistent; (b) change both UI **and** PDF to `#1F6F5C` (PDF edit is outside "UI look and feel only"); (c) UI-only `#1F6F5C` and accept mismatch. | **(a)** — preserves the guide's stated intent (consistency) with zero PDF change. Adopt (b) only if the new green is explicitly wanted; then split a separate PDF task. |
| **D2** | `search_city` (guide §6) does not exist and `streamlit-searchbox` is not installed. | No `search_city` in the repo; `mas_fitness_diet/requirements.txt` lists only streamlit, langgraph, langchain-core, groq, pydantic, python-dotenv, reportlab, pytest. Also `docs/NEXT_PHASE_PLAN.md:108` wants a *canonical* City object (lat/lon/country), not a string. | (a) Add the dependency + a small local city-search helper, and keep sending the selected string in `profile_data["location"]` (guide §6); (b) also change the payload/schema to a City object now (backend change, contradicts "UI only"). | **(a)** for this UI pass. Canonical City stays a separate backend phase. |
| **D3** | Guide §5 lists six measurements (chest, waist, belly, thigh, **hip, neck**); the schema accepts only four. | `schemas/user_profile.py:124-133` `BodyMeasurements` has `chest_cm`, `waist_cm`, `belly_cm`, `thigh_cm`; `UserProfile` has `extra="ignore"`, so `hip`/`neck` keys would be silently discarded. Fields are also nested under `body_measurements`, not flat. | (a) Show four supported fields, sent as `profile_data["body_measurements"]` dict, `0 → None`; (b) add `hip_cm`/`neck_cm` to the schema (backend change). | **(a)**. Show a caption that only these four are used. Drop hip/neck from the UI rather than collect data that is thrown away. |
| **D4** | Guide §4 mentions an "AI decides goal vs I choose goal" radio, but nothing consumes `goal_mode`. | `schemas/user_profile.py:96-99,169` defines `GoalMode`; `graph/` has **no** reference to `goal_mode` — only a schema test uses it (`tests/test_schemas.py:137-139`). | (a) Omit the radio until the workflow honours `goal_mode`; (b) include it anyway (would be cosmetic/misleading). | **(a)**. Defer to the backend next-phase work. |
| **D5** | Guide §4 recommends removing `st.form`, but the smoke test asserts a form exists. | `tests/test_app_smoke.py:16` asserts `len(at.form) == 1`; line 20-22 clicks `at.button[0]`. | (a) Update the smoke test to the new no-form structure (assert 0 forms, click the "Generate my plan" button by label); (b) keep `st.form` and accept that advanced/city/goal widgets cannot rerun (violates guide §4's "Important Streamlit limitation"). | **(a)** — the form is the root cause of the rerun problem the guide wants fixed. Test edit is in scope. |
| **D6** | Guide §8 wants an `st.metric` row for BMI / TDEE / target kcal, but the response has none of these fields. | `application/controller.py:45-53` `ReportResponse` = `success`, `message`, `pdf_bytes`, `error_code`, `request_id`, `summary`. BMI only appears as text inside `summary` (`:103-105`). | (a) Skip the metric row entirely, as the guide itself permits ("otherwise skip, do not change the controller"); (b) recompute metrics in the UI from the profile via `services/calculations.py` (duplicate work); (c) extend `ReportResponse` (backend change). | **(a)**. Keep the BMI text already present in `summary`. |

## 2. Assumptions (not decisions — will apply unless corrected)

- **UI-only scope:** changes are limited to `.streamlit/config.toml`, `mas_fitness_diet/app.py`,
  `mas_fitness_diet/requirements.txt` (one new dependency), a small local city-search
  helper, and `tests/test_app_smoke.py`. No controller, schema, graph, agent, PDF, or
  validation changes.
- The controller contract stays byte-for-byte: `generate_user_report(profile_data,
  on_step=on_step)`, the `profile_data` key names, schema enums, and the `TypeError`
  fallback for a stale cached controller (`app.py:182-190`).
- Helpers `_pretty`, `_options`, `_split_list` stay unchanged (`app.py:33-42`).
- `st` version is `>=1.68.0` (`requirements.txt:7`), so `st.tabs`, `st.toggle`,
  `st.container(border=True)`, `st.status`, `st.popover`/`help=` tooltips are available.
- `.streamlit/config.toml` keeps its existing `[server]` and `[browser]` keys
  (`headless`, `enableCORS`, `enableXsrfProtection`, `gatherUsageStats`). The guide's
  TOML snippet is **merged**, not pasted over the file.
- Mobile support means a CSS media query that stacks `[data-testid="stHorizontalBlock"]`
  columns below ~640px; Streamlit does not stack `st.columns` automatically.
- Theme CSS uses `var(--secondary-background-color)` (guide §3) rather than hardcoded
  colours, so dark mode works. The hero gradient keeps its fixed white text intentionally.
- No network calls in tests; city search is a static local list.

## 3. Baseline evidence (verified before planning)

- `app.py` is 217 lines: `layout="centered"`, one `st.form`, layout slider `1..7`
  (`:120`), plain `st.progress` (`:174`), success/error blocks (`:192-210`).
- `ReportResponse` exposes no numeric metrics; `summary` is a " · "-joined string.
- `MIN_WORKOUT_DAYS = 1`, `MAX_WORKOUT_DAYS = 7` (`config/constants.py:13-14`).
  A UI slider of 3–7 is valid against the current schema; no constant change needed.
  (`docs/NEXT_PHASE_PLAN.md` Phase 1 separately plans to make the schema 3–7.)
- `goal_mode` is schema-only; no workflow node reads it.
- No `search_city`, no `streamlit-searchbox`, no city dataset in the repo.
- Existing plan `docs/IMPROVEMENTS_PLAN.md` P2.1 covers part of guide §7 (progress
  feedback). This plan subsumes that UI piece; the rest of P2.1 (age/target hints)
  is included in Phase 3 below.

## 4. Non-goals

Backend changes implied by `docs/NEXT_PHASE_PLAN.md` (DOB, canonical City object,
AI goal logic, 10-option meal tables, body-fat estimate, season dataset), PDF changes,
FastAPI, persistence, auth, accounts, extra heavy dependencies.

## 5. Phased plan and verification

Each phase ends with a check. Do not start the next phase while the previous check fails.

### Phase 0 — Confirm decisions + capture baseline
1. Resolve D1–D6 with the user; record answers in §1.
2. Run `pytest mas_fitness_diet/tests -q` and record the baseline count.
   **Verify:** decisions recorded; baseline green.

### Phase 1 — Theme, page shell, CSS, sidebar, footer (guide §§1–3, 9)
1. Merge theme colours into `.streamlit/config.toml` (per D1), add `maxUploadSize = 5`
   under `[server]`; leave the other server/browser keys intact.
2. Switch `set_page_config` to `layout="wide"`.
3. Inject the global CSS once (`st.markdown(CSS, unsafe_allow_html=True)`) with
   `.block-container {max-width:1000px}`, hero/card/badge classes, button radius,
   metric styling, and the mobile media query. Use theme variables.
4. Replace `st.title`/`st.caption` with the hero (title, one-line tagline, 3 badges:
   "Personalized", "Seasonal food", "PDF report") using `st.html`/`st.markdown`.
5. Sidebar: numbered stepper with icons (keep the existing 4 steps, wording intact)
   and a compact `st.container(border=True)` privacy card.
6. Shrink/centre/mute the disclaimer caption; keep `st.divider()`.
   **Files:** `.streamlit/config.toml`, `mas_fitness_diet/app.py`.
   **Verify:** `pytest mas_fitness_diet/tests/test_app_smoke.py -q`; manual
   `streamlit run` spot-check at desktop + ~375px width in light and dark themes.

### Phase 2 — Form → session_state, tabs, validation, advanced options (guide §4–5, 7–8 of the guide's details)
1. Remove `st.form`; store every widget value in `st.session_state` with keys matching
   the current local variable names. One primary "Generate my plan" button at the end.
2. Four `st.tabs`: **Personal**, **Goal**, **Training**, **Food and health**.
   Group related inputs with `st.container(border=True)`; add `help=` tooltips to
   activity level and experience.
3. Required fields marked `*`; inline validation (empty name, height/weight 0, age < 18)
   shown before submit and blocking generation. Use placeholders/`st.warning`, not
   `st.stop()` (so the footer still renders).
4. Health fields move into `st.expander("Health information (optional)")`.
5. Workout-days slider becomes 3–7 (currently 1–7), default 4.
6. Advanced toggle `st.toggle("Advanced options (body measurements)")` outside tabs;
   when on, show the four schema-supported fields in three columns (guide §5 pattern),
   `0 → None`, send only `profile_data["body_measurements"]` (per D3), with a short
   measuring caption. Hidden by default.
   **Files:** `mas_fitness_diet/app.py`.
   **Verify:** AppTest renders all four tabs, advanced fields absent by default and
   present after toggle; invalid submit produces no controller call.

### Phase 3 — City autocomplete (guide §6)
1. Add `streamlit-searchbox` to `mas_fitness_diet/requirements.txt` (root file only
   references it, no edit needed there).
2. Add a small local helper (e.g. `mas_fitness_diet/services/city_search.py`) exposing
   `search_city(query: str) -> list[str]` over a static India city list, case-insensitive,
   prefix/substring match, deduplicated, capped at ~10 results, no network.
3. Replace the `Location*` text input with `st_searchbox(search_city, key="city",
   placeholder="Start typing your city")`; keep `profile_data["location"]` as the
   selected string (per D2).
   **Files:** new helper, `requirements.txt`, `app.py`.
   **Verify:** helper returns strings for partial queries and `[]` for no match;
   AppTest no exception; no network calls in tests.

### Phase 4 — Progress + result + error UX (guide §§7–8)
1. Replace `st.progress` with `st.status("Creating your plan...", expanded=True)`;
   keep a progress bar inside it; `on_step` writes each `step_labels` label with a
   check mark as it completes; always clean up in `finally` (equivalent of
   `progress.empty()`).
2. Preserve the `try / except TypeError / finally` structure and the exact controller
   call.
3. On success: `st.success` banner, summary in a styled `.card`, download button
   (full width) with reference ID caption, and an optional "Generate another plan"
   button that clears `st.session_state`.
4. Metric row skipped per D6.
5. On error: `st.error` + short "what to try next" hint; keep the error-code caption.
   **Files:** `mas_fitness_diet/app.py`.
   **Verify:** AppTest submit with no key → friendly error, no uncaught exception;
   success path mock still downloads a PDF (extend smoke test with a mocked controller).

### Phase 5 — Tests, full verification, docs closeout
1. Update `tests/test_app_smoke.py` for the no-form structure (D5): assert 0 forms,
   locate the generate button by label, exercise advanced toggle and invalid submit,
   and keep the "renders without secrets" guarantee.
2. Run the full suite and a real `streamlit run` smoke check.
3. Record results in this document's acceptance section.
   **Files:** `tests/test_app_smoke.py`, this plan.
   **Verify:** `pytest mas_fitness_diet/tests -q` green; `streamlit run
   mas_fitness_diet/app.py` renders and a PDF downloads with a configured key.

## 6. Guide-section traceability

| Guide § | Change | Phase | Verification |
|---|---|---|---|
| 1 Theme | Merged config, palette per D1 | 1 | light/dark spot-check |
| 2 Page setup | `wide` + centred block, hero, stepper sidebar | 1 | AppTest + screenshots |
| 3 Global CSS | One injection, theme variables, mobile media query | 1 | mobile-width check |
| 4 Form layout | No form, state, 4 tabs, validation, tooltips, 3–7 days | 2 | AppTest |
| 5 Advanced options | Toggle, four supported fields, `0 → None` | 2 | AppTest toggle test |
| 6 City autocomplete | New dependency + local search helper | 3 | helper unit test |
| 7 Progress display | `st.status` + check-marked steps + cleanup | 4 | mocked submit test |
| 8 Result section | Banner, card, download, reset; metrics skipped (D6) | 4 | mocked success/error tests |
| 9 Footer | Smaller, centred, muted; divider kept | 1 | visual check |
| 10 Acceptance | Checklist below | 5 | full suite + manual run |

## 7. Acceptance checklist (from guide §10, with decisions applied)

- [ ] `streamlit run mas_fitness_diet/app.py` starts and the PDF still downloads.
- [ ] `profile_data` keys unchanged except the optional `body_measurements` object (D3).
- [ ] Correct in light and dark themes and at mobile width.
- [ ] Advanced options hidden by default.
- [ ] City autocomplete works; selection saved as a string in `profile_data["location"]` (D2).
- [ ] Workout days limited to 3–7.
- [ ] Inline validation blocks an empty or invalid submit.
- [ ] Controller call, `TypeError` fallback, helpers, enums, and schema untouched.
- [ ] `pytest mas_fitness_diet/tests -q` green (no network, no API key).

## 8. Explicitly deferred (not in this plan)

D1(b) PDF recolour; D2(b) canonical City payload; D3(b) hip/neck schema fields;
D4 AI goal mode (backend support missing); D6 numeric metric row. Each belongs to
`docs/NEXT_PHASE_PLAN.md` or `docs/IMPROVEMENTS_PLAN.md`, not this UI pass.

## 9. Confirmation gate

Per the guide's rule ("Do not start coding until the user confirms the plan"),
implementation starts only after D1–D6 are answered and this plan is approved.
