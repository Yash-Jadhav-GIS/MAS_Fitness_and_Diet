# Next Phase Plan — from `gym-context/Imp.md`

**Status:** plan only. No code, schemas, docs-in-code, or dependencies were changed.
**Source of requirements:** `gym-context/Imp.md` (git-ignored local context).
**Relationship to `docs/IMPROVEMENTS_PLAN.md`:** that plan polishes the current
MVP; this plan implements the next-phase feature set. The PDF width fix
(P0.2 there) is a prerequisite for the PDF work below.

## Assumptions and ambiguities that must be decided first

These are **not** resolved by this plan. Each needs a user decision before the
corresponding phase starts.

1. **FastAPI.** `Imp.md` lists FastAPI in the stack. The repo currently has no
   API layer: `mas_fitness_diet/app.py` calls `application/controller.py`
   directly. Assumption for planning: **no FastAPI service is added** unless
   explicitly confirmed; adding it is infrastructure beyond the stateless MVP.
2. **DOB replaces `age`.** Current `UserProfile.age: int` and
   `validate_eligibility()` enforce 18+. Assumption: DOB becomes the source of
   truth and age is derived at generation time; the 18+ rule must stay before
   any LLM call.
3. **Ten options per meal table vs the current 7-day plan.** Current
   `NutritionPlan` is one breakfast/lunch/snack/dinner per day for 7 days.
   Assumption: the new design **replaces** it with four tables of exactly ten
   options. If both are wanted, this is a much larger change and needs its own
   decision.
4. **Season and region data.** `Imp.md` requires "never out-of-season" and
   "locally available foods", but also parks a seasonal lookup table.
   Geocoding (Nominatim/Photon) returns coordinates, not food availability.
   Assumption: a minimal deterministic region+season allow/deny list is built
   in-repo; no external food database in this phase.
5. **Metabolism adaptation** needs weight history. Assumption: no persistence
   is added; the adaptation uses an optional "reported actual weight" supplied
   at regeneration time. Real weekly check-ins belong to the later progress
   phase (roadmap v1.4).
6. **Body-fat estimate.** "Where possible" needs a named formula. Assumption:
   US Navy circumference method with gender-specific constants, returned as an
   estimate with an explicit disclaimer; skipped when measurements are absent.
7. **Parked items that already exist.** `Imp.md` parks "safety rails",
   "validate-and-retry node" and "tests". The MVP already has
   `services/safety_service.py`, a bounded correction loop in `graph/nodes.py`,
   and 78 tests. Assumption: these mean *advanced* versions; nothing existing
   is deleted or weakened.
8. **Explicit deficit/surplus.** Current metrics say "No calorie deficit or
   surplus has been applied automatically." Assumption: show the computed
   target and an explicit, bounded goal-based adjustment while keeping the
   estimate/not-prescription disclaimer.
9. **Unicode glyph bug.** The `■` issue described in `Imp.md` §5 has not been
   reproduced in this repo. Assumption: reproduce it first; do not embed a font
   until the failing character is identified.

## Non-goals

No database, accounts, authentication, hosted API layer (pending decision 1),
food-composition database, progression/deload, injury/equipment modelling, or
RAG. None of the existing safety gates are relaxed.

## Current → target gap

| Area | Current code | Target from `Imp.md` |
|---|---|---|
| Identity | `age: int`, free-text `location` | DOB-derived age, canonical city + lat/lon + country |
| Goal | manual enum only | manual **or** AI-decided |
| Body data | height, weight | optional chest/thigh/belly/waist circumferences, body-fat estimate |
| Activity | single `workout_preference`, days 1–7 | multiple activity types, days 3–7 |
| Diet plan | 7 days × 1 option per meal | 4 tables × exactly 10 options, kcal shares 25/30/15/30 |
| Workout rows | int `sets`/`reps`, no weight range or unit | rep ranges/units, weight range, "why" note, cardio duration/intensity |
| Metrics | BMI, BMR, TDEE, **no** deficit applied | + body fat, calorie target first, explicit deficit/surplus |
| Context | none | region + generation date → seasonal/local food rules |
| Validation | allergens, claims, schedule, duration | + 10 options, split sums to 100, DOB age, season, goal consistency |
| PDF | Helvetica, `•` lists, forced page breaks | Unicode TTF, humanized enums, bullets, weekdays, header/footer, colored day headers |

## Phased plan (each phase ends with a verification step)

### Phase 0 — Decision gate and reproduction (no code)
1. Record decisions 1–9 above in this document or `Imp.md`.
   **Verify:** every decision has an owner and an explicit answer.
2. Reproduce the PDF glyph bug with a report containing non-Latin text,
   `\u2011`, and `\u2013`. **Verify:** a saved PDF shows the bad glyph, or the
   bug is marked not reproducible and the font work is scoped accordingly.

### Phase 1 — Input and contract foundation
1. Extend `schemas/user_profile.py`: `date_of_birth`, canonical city object,
   optional circumference fields, `goal_mode` (manual/AI), activity-type list,
   `workout_days` 3–7. Derive age from DOB at validation time; keep the 18+
   eligibility error path in `application/controller.py`.
2. Add matching enums/constants in `config/constants.py`; keep enum values
   machine-readable and add a single shared humanizer for UI and PDF.
3. Tests: DOB boundary (17/18), invalid DOB, city shape, days 2/3/7/8,
   AI-goal selection, enum humanization.
   **Verify:** `pytest mas_fitness_diet/tests/test_schemas.py -q` green, plus
   `test_workflow.py::test_underage_request_rejected_before_any_llm_call`
   still passes with zero LLM calls.

### Phase 2 — Deterministic computation and context
1. In `services/calculations.py`: keep gender-specific Mifflin-St Jeor, add
   body-fat estimate (decision 6), compute the goal calorie target **first**,
   and expose an explicit bounded deficit/surplus (decision 8). No arithmetic
   in prompts.
2. Add a small in-repo region+season dataset and a deterministic filter used by
   the diet agent (decision 4). Generation date is stored in the per-request
   state, which is already JSON-compatible and discarded afterwards.
3. Tests: male/female BMR, known body-fat cases, target bounds, season
   in/out-of-season cases, region mismatch, no-network execution.
   **Verify:** `pytest mas_fitness_diet/tests/test_calculations.py -q` green.

### Phase 3 — Streamlit UI (foundation first)
1. Add `streamlit-searchbox` city type-ahead over a local India city list, with
   Nominatim/Photon fallback only when the local list has no match; persist the
   canonical city, lat/lon and country, never free text. Pin the new dependency.
2. Add an opt-in "Advanced options" expander for body measurements and a
   manual/AI goal toggle. Default flow stays as simple as today.
3. UI humanization via the shared helper from Phase 1.
4. Tests: AppTest render with and without advanced options, mocked autocomplete,
   submit with canonical city, no exception, no key required.
   **Verify:** `pytest mas_fitness_diet/tests/test_app_smoke.py -q` green.

### Phase 4 — Output contracts, agents, validation
1. Replace `schemas/fitness.py::Exercise` with a unit-aware shape (rep range or
   duration/intensity, weight range, optional "why"); require full-body coverage
   across the chosen days; support the activity types from Phase 1.
2. Replace `schemas/nutrition.py::NutritionPlan` with four tables of exactly ten
   options, each with `Sr No | Option | Food items with quantity | Total kcal`,
   filtered by preference, region and season; enforce the 25/30/15/30 split.
3. Update `prompts/*` and `graph/nodes.py` minimally to use the new contracts;
   keep the existing correction loop and safety gates intact.
4. Extend `services/validation_service.py` with: goal consistency across both
   plans, ten options per table, split sums to 100, season rule, and unit-aware
   workout checks. Preserve structured, value-free findings so correction
   prompts stay deterministic.
5. Tests: new schema cases, each validation rule, one correction-loop case,
   and all existing safety/agent tests.
   **Verify:** full suite green; no network or key needed.

### Phase 5 — PDF overhaul
1. Fix width overflow first (`docs/IMPROVEMENTS_PLAN.md` P0.2).
2. Apply `Imp.md` §5: Unicode TTF embedding (decision 9), replace `\u2011` and
   `\u2013`, humanize enums, show explicit deficit/surplus, render lists as
   real bullets without duplicates, real weekday names, colored day headers,
   header/footer with `Page X of Y`, request ID and disclaimer, and unit-aware
   workout rows (cardio uses duration/intensity, not `1 sets x 1 reps`).
3. Tests: full, partial and minimal reports; width-in-bounds assertions;
   footer/heading presence; font embedded; glyph regression case.
   **Verify:** generated PDFs for all three cases render without exception;
   visual spot-check of one full report.

### Phase 6 — Metabolism adaptation (decision 5)
1. Accept optional "reported actual weight" on regeneration; compare predicted
   vs actual and recompute the effective TDEE/target with a bounded adjustment.
   Cover both `Imp.md` cases (3000 kcal surplus without gain; 1500 kcal deficit
   with gain).
2. Tests: both cases, missing reported weight (no change), outlier guard.
   **Verify:** `pytest mas_fitness_diet/tests -q` green.

### Phase 7 — Documentation and closeout
1. Update `docs/HLD_TO_CODE.md` for every changed HLD section and mark the
   previously partial items resolved. Keep `README.md` setup instructions
   accurate for the new inputs/dependency.
2. Full suite + quick manual Streamlit run.
   **Verify:** all tests pass; `streamlit run mas_fitness_diet/app.py` renders
   without a configured key.

## Acceptance criteria

- All stages verified as listed above; no network or API key required by tests.
- DOB-derived 18+ eligibility still blocks before any LLM call.
- Every meal table has exactly ten preference/season-compliant options and the
  kcal split sums to 100.
- Workout days are 3–7, cover the full body, and use unit-aware prescriptions.
- PDF has no missing-glyph boxes, fits the page, and carries the new header/
  footer.
- No new persistence, auth, or API layer unless decision 1 says otherwise.

## Open decisions before Phase 1

Decisions 1–9 at the top of this document. The most blocking ones are:
FastAPI or not; 10-option tables replacing the 7-day plan; season dataset source;
and whether metabolism check-ins may store data.
