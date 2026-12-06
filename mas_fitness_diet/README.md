# mas_fitness_diet

Application package for the MAS Fitness & Diet Planner.

- Entry point: `app.py` (`streamlit run mas_fitness_diet/app.py` from repo root)
- Request lifecycle: `application/controller.py`
- Contracts: `schemas/` · Orchestration: `graph/` · Agents: `agents/`
- Deterministic services: `services/` · Prompts: `prompts/` · PDF: `templates/`, `services/pdf_generator.py`
- Tests: `tests/`

Configuration template: `.env.example` (placeholders only — the repository
`.env` is intentionally empty). See the [root README](../README.md) for setup,
testing and Streamlit Cloud deployment instructions.
