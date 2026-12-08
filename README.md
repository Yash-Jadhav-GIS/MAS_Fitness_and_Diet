# MAS Fitness & Diet Planner

AI-powered, stateless multi-agent app that turns an adult user's profile into a
downloadable, personalized fitness and nutrition PDF.

- **UI:** Streamlit
- **Orchestration:** LangGraph (profile analysis → safety routing → parallel
  nutrition/fitness generation → aggregation → validation → PDF)
- **LLM:** Groq (model configurable, default `openai/gpt-oss-120b` — a free-tier model)
- **Contracts:** Pydantic v2 · **PDF:** ReportLab · **Config:** python-dotenv

> The app is informational. It is **not** medical advice, diagnosis, or treatment.
> It is available to adults aged 18+ and rejects underage requests before any
> LLM call. No profile or report is stored.

## Project layout

```
GymMas/
├── .env                      # intentionally EMPTY – no keys committed
├── .env.example?             # see mas_fitness_diet/.env.example (placeholders only)
├── .streamlit/
│   ├── config.toml           # theme / server settings
│   └── secrets.example.toml  # placeholder for Streamlit Cloud secrets
├── gym-context/HLD.md        # source of truth (HLD + LLD)
├── docs/HLD_TO_CODE.md       # side-by-side HLD → code traceability
└── mas_fitness_diet/
    ├── app.py                # Streamlit entry point
    ├── requirements.txt
    ├── application/controller.py
    ├── config/  schemas/  agents/  graph/  services/  prompts/  templates/
    ├── utils/
    └── tests/
```

## Run locally

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    |    macOS/Linux: source .venv/bin/activate
pip install -r mas_fitness_diet/requirements.txt

# Add YOUR key to mas_fitness_diet/.env (locally only):
#   GROQ_API_KEY=your_own_key_here
# Or create .streamlit/secrets.toml from secrets.example.toml.

streamlit run mas_fitness_diet/app.py
```

Configuration is read from environment variables, local `.env`, or Streamlit
secrets (secrets win). All settings are optional except `GROQ_API_KEY`, which is
required only when generating a plan. The UI shows a setup warning until it is
available. See [`mas_fitness_diet/.env.example`](mas_fitness_diet/.env.example).

## Tests

```bash
pytest mas_fitness_diet/tests -q
```

Unit tests mock Groq responses, so no API key or network access is needed.
See `mas_fitness_diet/tests/README.md` if present for details.

## Weekly plan PDF

The customizable weekly-plan export uses ReportLab with the bundled
`mas_fitness_diet/templates/fonts/DejaVuSans*.ttf` fonts. PDF layout and the
palette are defined in `mas_fitness_diet/pdf_report.py`; edit its color
constants near the top to change the accent, card, zebra, or meal-slot colours.
The existing report PDF remains available through the report-generation
workflow.

Run `python pdf_report.py` from `mas_fitness_diet/` to render the preview
fixture to `mas_fitness_diet/sample_plan.pdf`.

## Publish on Streamlit Cloud (final MVP step)

1. Push this repository to GitHub. Confirm that `.env` is empty and that no
   real key appears in any tracked file (search the repo for your key prefix —
   only placeholder text should match).
2. Go to <https://share.streamlit.io> → **New app** and select the repo/branch.
   - **Main file path:** `mas_fitness_diet/app.py`
   - Leave the working directory at the repository root so `.streamlit/config.toml` is picked up.
3. Open **App settings → Secrets** and paste:

   ```toml
   GROQ_API_KEY = "your_own_key_here"
   GROQ_MODEL = "openai/gpt-oss-120b"
   ```

   Get a **free** key at <https://console.groq.com/keys> (no card needed).
   Free models include `openai/gpt-oss-120b`, `openai/gpt-oss-20b` and
   `qwen/qwen3.8-27b`; Llama 3.3 70B is Enterprise-only on Groq. Limits are
   published at <https://console.groq.com/docs/rate-limits> (a tightening to
   10 requests/minute and 100 requests/day was announced for 14 Dec 2026).
   Never use keys from public "free key" lists — they are leaked keys that get
   revoked and can expose your usage to strangers.

   Choose your own supported Groq model if desired. **Do not** put the key in
   `.env`, `app.py`, or any file in the repository.
4. Click **Deploy**. Once the app is healthy, use **Share → Public link** to make
   it accessible to everyone.
5. Set a Groq spend/rate limit on your key, and monitor usage. The app has no
   authentication by design (MVP scope), so anyone with the link can generate a
   report.

Notes: the repository-root `requirements.txt` pulls in the canonical
`mas_fitness_diet/requirements.txt`, so Streamlit Cloud installs everything
regardless of where it looks. There is no database, no persistent storage, and
no server-side report retention.

## Architecture and safety

All hard rules are deterministic Python: age eligibility, BMI/BMR/TDEE
calculations, allergy/diet/exercise restrictions, critical-condition stops,
structured-output validation, and bounded retries. The LLM only reasons and
drafts content; its output is treated as untrusted until it passes Pydantic and
deterministic checks. Critical safety failures are never retried as ordinary
content errors.

See [`docs/HLD_TO_CODE.md`](docs/HLD_TO_CODE.md) for a side-by-side mapping from
every HLD section to the implementing file and its tests.
