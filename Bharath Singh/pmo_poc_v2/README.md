# PMO Defect Triage Assistant v2.0 — OpenAI-powered POC

A standalone, runnable Python/Streamlit proof of concept for one fictional project, with 100–500 generated Jira-like defects per on-demand review. This replaces v1's rule-only AI simulation with real OpenAI LLM requests, while retaining deterministic business calculations and human review. It is not a Copilot Studio deployment and does not connect to Jira, SharePoint, Teams, Outlook, or Power BI.

## Quick start — macOS (recommended for your current setup)

1. Stop the old Streamlit app with Ctrl+C, then extract the v2 ZIP and open the **pmo_poc_v2** directory in VS Code or Terminal. Keep v1 separate.
2. Check Python 3.10+ (3.11 or 3.12 recommended):
   `python3 --version`
3. Run the following from inside the extracted directory:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   python -m pip install --upgrade pip
   python -m pip install -r requirements.txt
   cp .env.example .env
   ```

4. Open **.env** in VS Code and replace the placeholder with your OpenAI API key. Do not use your ChatGPT password. API usage is separate from your ChatGPT subscription and may incur charges. Configure API billing/limits in your OpenAI account as appropriate.

   ```dotenv
   OPENAI_API_KEY=your_actual_key_here
   OPENAI_MODEL=gpt-4.1-mini
   ```

   The model is configurable. Use an OpenAI model your API project can access that supports the Responses API and Structured Outputs. The .env file is ignored by Git. Do not share it, paste your key into chat or commit it to source control. Existing exported shell environment variables take precedence over .env. Restart the application after changing .env.

5. Run automated tests (no paid API calls):

   ```bash
   python -m unittest -v
   ```

6. Launch:

   ```bash
   python -m streamlit run app.py --server.address 127.0.0.1
   ```

   Open http://127.0.0.1:8501. If the old v1 instance is still occupying the port, stop it or use `--server.port 8502` and open http://127.0.0.1:8502.

## Windows PowerShell

From the extracted directory:

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit .env as above. Then:

```powershell
.venv\Scripts\python -m unittest -v
.venv\Scripts\python -m streamlit run app.py --server.address 127.0.0.1
```

No PowerShell activation is required. Installation requires internet access; AI functions require access to the OpenAI API. The dashboard and deterministic review work without a key.

## Demo walkthrough

1. Open the dashboard. It generates a 300-record synthetic run by default. Change the volume, seed, or SLA values in the sidebar, then click **Generate & run deterministic review**. Dates are relative to the saved run date. The same seed, date and volume reproduce the same dataset.
2. Enable the **I agree to send synthetic defect context ... to OpenAI** checkbox. The key remains in .env. The interface shows whether a key is configured, not whether authentication is successful.
3. Go to **OpenAI review**. Select active defects, 10 records and click **Run OpenAI review** to start small. OpenAI interprets descriptions, suggests P0–P3, explains recommendations, assesses RCA quality and suggests follow-up actions. Compare existing priority vs recommended priority.
4. Repeat or select All pending to review the whole active scope; use All defects to include closed defects. Requests are sent in chunks of up to 15, with a progress indicator and partial successful batches saved. A 500-record full review may take many requests and incur charges; start small. Changing the configured review model requires a new run to avoid mixing review models. Rows not yet AI-reviewed show a clearly labelled synthetic scenario reference, not an AI claim.
5. Review **Overview & reports**. Python produces exact totals, priority distribution, top five escalation risks and owner-wise actions; **Generate AI executive summary** calls OpenAI to draft a leadership brief from those computed facts. Download reports and CSV files.
6. Review **Defects & actions**, filter by recorded priority, component owner, risk and download the action tracker.
7. Go to **Escalations**, inspect the reasons, approve/reject locally with reviewer and reason. The decision is an audit record, not a Jira update or sent notification.
8. Go to **RCA review** to see six-field completeness, missing/placeholder fields and qualitative OpenAI feedback for reviewed records.
9. Go to **Ask the agent**. Try:
   - Which component owners have the most SLA breaches?
   - Show P0 defects that are overdue.
   - Why is DEF-0001 recommended for escalation?
   - Review RCA quality for DEF-0002.
   - Draft an escalation email for the most urgent defects.
   - Prepare a management status report with top risks and recovery actions.
   Expand tool evidence to inspect Python-calculated counts, filters and defect IDs. Drafts are not sent.
10. In **Evaluation**, enter independently measured manual and AI-assisted end-to-end minutes for equivalent scope, including human verification; save and download the evaluation results. Review AI coverage, agreement with synthetic reference labels and reported token usage.

## Enterprise architecture versus this POC

| Enterprise design | POC v2 |
|---|---|
| Copilot Studio agent / enterprise LLM | OpenAI Responses API via official Python SDK |
| Power Automate | Python workflow orchestration and deterministic engine |
| Jira | Reproducible synthetic Jira-like dataset |
| SharePoint Lists | Local SQLite |
| Power BI | Streamlit dashboards |
| PMO approval through Power Platform | Local approve/reject and audit |
| Teams and Outlook | OpenAI-generated draft text only; no sending |
| Enterprise IAM / DLP | Demo safeguards; enterprise approval still required |

## Internal architecture

```text
PMO Lead -> Streamlit app.py -> synthetic dataset (engine.generate)
                             -> deterministic review (engine.review)
                             -> OpenAI review_batch (ai.py, explicit button)
                             -> validated structured AI assessments
                             -> deterministic re-calculation / dashboard
                             -> SQLite (storage.py) + CSV/report exports
PMO question -> OpenAI planner -> validated allowlisted tools (agent.py)
             -> Python evidence -> OpenAI final answer -> UI
Leadership report -> authoritative aggregate -> OpenAI narrative (optional)
Human approval -> local audit only
```

The agent is a bounded plan/execute/synthesize orchestration pattern: the LLM chooses up to four typed read-only queries. Python enforces the argument schema, project dataset, supported tools, filters and row limits. It then passes actual results to the LLM for an answer. No arbitrary SQL, Python execution, Jira modifications or network tools are exposed. It does not use LangGraph or a vector database because this structured dataset can be queried directly. Previous conversation is limited to the last six user/assistant messages. Chat is per session and can be exported.

OpenAI review uses the Responses API with strict JSON Schema output. Severity is based on text and customer impact; the synthetic reference label and recorded priority are withheld during classification. AI-generated severity is a recommendation; metrics use recorded priority for SLA. Exact IDs and allowed values are validated before results enter the review. A failed batch is rejected. Completed batches can be resumed. The OpenAI narrative and agent response may still contain reasoning errors; compare with authoritative evidence. They are not certified factual reports.

### Code map

- `app.py`: Streamlit UI, configuration, run orchestration, explicit API calls, outputs and evaluation.
- `engine.py`: synthetic Jira-like records, authoritative date/threshold calculations, risk ranking, aggregation and report generation.
- `ai.py`: .env loading, OpenAI SDK adapter, severity and RCA LLM prompts, structured response validation, executive synthesis.
- `agent.py`: LLM-selected read-only query plan, locally validated execution, grounded answer synthesis.
- `storage.py`: SQLite snapshots, decision audit and productivity measurements.
- `test_engine.py`, `test_ai.py`, `test_storage.py`, `test_ui.py`: local tests including mocked OpenAI calls and Streamlit AppTest.
- `.env.example`: configuration template, never a real key.
- `.streamlit/config.toml`: loopback bind, telemetry disabled.
- `poc_v2.sqlite`: generated on first run, not supplied. v1's database is untouched. Reopen recent saved runs from sidebar. Stop the application before deleting this file to reset demo state.

## Business rules and assumptions

- Priority definitions: P0 production blocker or serious safety/customer impact; P1 major functionality issue; P2 workaround available; P3 minor inconvenience. Recommendations require SME approval.
- Age = current date minus creation date for active defects; closed age = closure date minus creation date.
- Days since update = review date minus last update.
- Due-date overdue = active defect, due date is present and earlier than the review date. Missing due date is a separate risk; it is not treated as overdue.
- SLA = calendar days from triage acceptance, strictly exceeding threshold. Defaults P0=1, P1=7, P2=14, P3=30 are provisional only. No pause/reset policy has been approved; none simulated. Closed SLA compliance is not assessed in this version. SLA violation is separate from due-date overdue.
- Escalation candidates: active recorded or recommended/reference P0 OR age >30 OR due date overdue >7 days OR customer impact OR reopened >3. These proposed thresholds require PMO approval. Ranking is deterministic: highest recorded/recommended priority, customer impact, escalation flag, overdue duration, SLA days exceeded, age, ID.
- Ownership: assignee and component owner are distinct. Missing assignee triggers action even if component team is known.
- RCA: count genuine non-empty, non-placeholder fields (root cause, containment, permanent fix, validation, owner, target date). Presence score is unweighted out of six. LLM quality assessment is separate and based on documentation specificity, not technical truth or closure authorization.
- New today and closed today use explicit synthetic dates. Generated customer impact, reopens and ownership are illustrative rather than actual change histories.
- Synthetic descriptions are templated scenarios, not independent historical Jira data. Synthetic reference agreement over AI-reviewed records is a smoke metric; actual classification accuracy, escalation recall, RCA agreement and time savings need SME-labeled validation.

## POC success criteria and evidence

| Success criterion | POC demonstration |
|---|---|
| 50–70% reduction in manual defect review effort | Evaluation tab captures equivalent manual and assisted time; reduction = (manual - assisted)/manual × 100. Target, not achieved result. Include data preparation, AI latency and human verification. |
| Automated identification of aging and overdue defects | Deterministic rule tests and dashboard. |
| Automated generation of defect governance reports and management summaries | Exact TXT/CSV report; real OpenAI narrative after configuration. |
| Improved visibility of escalation candidates and SLA violations | Distinct KPIs, reasons and approval audit. |
| Consistent RCA assessment framework | Six-field completeness and real OpenAI qualitative review after configuration. |
| Secure and compliant operation within existing enterprise policies | Local synthetic-only demo, explicit API consent, scoped data, safe failures and no write tools. Formal policy approval, enterprise identity, RBAC, encryption, retention and audit integrity remain pending. |

## Security, data and costs

- Use fictional data only; no real defect import is provided. Do not paste internal data or secrets into chat. Pressing AI buttons or sending a question after consent transmits the relevant synthetic text and prompts to OpenAI. Runtime requires external API access for AI, unlike the fully offline v1.
- SDK points to the official OpenAI endpoint. Requests use `store=False` (not a guarantee of zero retention). Review applicable provider and company policies before confidential use.
- .env is local; key is never displayed, written to SQLite, embedded in prompts or printed in errors by this app. Never share an actual key or include .env in deliverable ZIPs.
- App is bound to 127.0.0.1. Reviewer names are self-declared; do not interpret the local approval as authenticated/authorized or immutable. SQLite is not encrypted and local users can edit it.
- Token usage is shown when the API returns it. Failed or retried calls may incur costs not fully represented by local counters. Check API usage and billing in your OpenAI account. Large reviews are explicitly initiated; no background polling.
- User-supplied requests and model outputs are untrusted. The app has read-only agent tools and structured outputs; guardrails reduce risks but do not guarantee absence of hallucinations or prompt injection. CSV exports prefix potential spreadsheet formula text with an apostrophe.

## Troubleshooting

- **No module named streamlit/openai:** run `python -m pip install -r requirements.txt` inside .venv.
- **No API key configured:** confirm .env is in the same directory as app.py, not .env.txt; restart app. Key must not be the placeholder.
- **401:** check key, API project and access.
- **429:** check API billing, quota and rate limits; retry after waiting or use a smaller batch.
- **400/403/404:** confirm model name and model access; choose an available Responses/Structured Outputs model in .env.
- **Incomplete API response:** no bad batch is applied; retry remaining records.
- **Port 8501 busy:** stop previous Streamlit process or select port 8502.
- **Tests:** `python -m unittest -v` from the source directory. All API-related tests mock the client and don't use a real key. Actual API execution requires your key and is not verified by mocks.

## Official API references

- https://developers.openai.com/api/docs/quickstart
- https://developers.openai.com/api/docs/guides/structured-outputs
- https://developers.openai.com/api/reference/resources/responses/methods/create
