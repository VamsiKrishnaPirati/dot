"""PMO Defect Triage Assistant v2: Streamlit UI for the synthetic POC."""
import json
import time
import uuid
from datetime import date
import pandas as pd
import streamlit as st
import storage
from engine import SLA, PRIORITIES, generate, review, aggregate, governance, evaluation, ranked, active_rows
from ai import AIError, OpenAIService, configured, configured_model, review_batch, leadership_summary, PROMPT_VERSION
from agent import ask

st.set_page_config(page_title="PMO Defect Triage Assistant", page_icon="📋", layout="wide")
storage.init()

def persist():
    storage.save_run(st.session_state.run_id, st.session_state.run)

def new_run(n, seed, sla):
    as_of = date.today()
    st.session_state.run_id = str(uuid.uuid4())
    st.session_state.run = {"as_of":as_of.isoformat(), "seed":seed, "sla":sla,
                            "raw":generate(n,seed,as_of), "ai":{}, "ai_model":None,
                            "summary":"", "summary_model":None, "prompt_version":PROMPT_VERSION,
                            "usage":{"calls":0,"input_tokens":0,"output_tokens":0},
                            "ai_seconds":0.0}
    st.session_state.chat = []
    persist()

def add_usage(service):
    for key, value in service.usage.items():
        st.session_state.run["usage"][key] += value
    persist()

def get_rows():
    rr=st.session_state.run
    return [review(d,date.fromisoformat(rr["as_of"]),rr["sla"],rr["ai"].get(d["id"])) for d in rr["raw"]]

def safe_csv(frame):
    # Avoid spreadsheet formula injection when opening AI-generated text in Excel.
    frame=frame.copy()
    for col in frame.select_dtypes(include=["object","string"]).columns:
        frame[col]=frame[col].map(lambda v: "'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@","\t","\r","\n")) else v)
    return frame.to_csv(index=False).encode("utf-8-sig")

st.title("PMO Defect Triage Assistant")
st.caption("OpenAI-powered synthetic-data POC · On-demand governance review")
st.warning("Synthetic data only. SLA and escalation policies are illustrative. AI recommendations are not official decisions. No real Jira, Teams, email, or enterprise connections.")
with st.sidebar:
    st.header("Review configuration")
    n=st.slider("Synthetic defects",100,500,300,step=25)
    seed=st.number_input("Dataset seed",value=42,step=1)
    st.caption("Illustrative SLA (calendar days from acceptance)")
    sla={p:int(st.number_input(f"{p} SLA days",min_value=1,max_value=365,value=v)) for p,v in SLA.items()}
    start=st.button("Generate & run deterministic review",type="primary",width="stretch")
    if start or "run" not in st.session_state:
        new_run(n,int(seed),sla)
    st.divider()
    st.subheader("OpenAI connection")
    model=configured_model()
    if configured(): st.success("API key configured (not yet verified)")
    else: st.info("No API key configured. Baseline review remains usable. Copy .env.example to .env, enter key, restart.")
    st.caption(f"Model: {model}")
    consent=st.checkbox("I agree to send synthetic defect context and my PMO questions to OpenAI. API usage may incur charges.",key="api_consent")
    ready=configured() and consent
    st.divider()
    previous=storage.list_runs()
    if previous:
        selected=st.selectbox("Saved review runs",previous,format_func=lambda r:f"{r[1][:19]} · {r[0][:8]}")
        if st.button("Open saved run",width="stretch"):
            loaded=storage.load_run(selected[0])
            if loaded:
                st.session_state.run_id=selected[0]
                st.session_state.run=loaded
                st.session_state.chat=[]
                st.rerun()
    st.caption("Local SQLite storage · No key stored in database")

rr=st.session_state.run
rid=st.session_state.run_id
as_of=date.fromisoformat(rr["as_of"])
rows=get_rows()
active=active_rows(rows)
stats=aggregate(rows,as_of)
st.caption(f"Run {rid[:8]} • {as_of.isoformat()} • {len(rows)} records • seed {rr['seed']} • policy {rr['sla']}")
if n!=len(rows) or int(seed)!=rr["seed"] or sla!=rr["sla"]:
    st.info("Sidebar data/policy changes apply when you generate a new review. Current results use the saved run configuration.")
metrics=st.columns(5)
for c,title,k in zip(metrics,["Active defects","Aging >30d","Due overdue","Provisional SLA breaches","Escalation candidates"],
                     ["open","aging","overdue","sla_breaches","escalations"]):
    c.metric(title,stats[k])
st.progress(stats["ai_reviewed"]/len(rows),text=f"OpenAI coverage: {stats['ai_reviewed']} of {len(rows)} defects (unreviewed rows show synthetic reference, not AI).")

overview, defects, ai_tab, escal, rca, chat, eval_tab=st.tabs(
    ["Overview & reports","Defects & actions","OpenAI review","Escalations","RCA review","Ask the agent","Evaluation"])

with overview:
    col1,col2=st.columns([1,1])
    with col1:
        st.subheader("Recorded priority distribution")
        st.bar_chart(pd.DataFrame({"Active defects":stats["recorded_priority"]}).reindex(PRIORITIES))
        st.write(f"New today: **{stats['new_today']}** · Closed today: **{stats['closed_today']}**")
    with col2:
        st.subheader("Ownership and risk")
        st.dataframe(pd.DataFrame(stats["by_team"]),hide_index=True,width="stretch")
        st.write(f"Missing assignees: **{stats['missing_owners']}** · Missing due dates: **{stats['missing_due']}**")
    st.subheader("Top 5 escalation risks")
    top=pd.DataFrame(stats["top_risks"])
    if top.empty: st.info("No escalation candidates.")
    else: st.dataframe(top[["id","priority","recommended","component_owner","age","overdue","reasons"]],hide_index=True,width="stretch")
    report=governance(rows,rid,as_of,rr["sla"])
    st.subheader("Daily governance report — calculated facts")
    st.text(report)
    st.download_button("Download governance report",report,"governance_report.txt")
    st.download_button("Download full reviewed data",safe_csv(pd.DataFrame(rows)),"defect_review.csv","text/csv")
    st.download_button("Download original synthetic data",safe_csv(pd.DataFrame(rr["raw"])),"synthetic_defects.csv","text/csv")
    st.subheader("OpenAI leadership summary")
    if st.button("Generate AI executive summary",disabled=not ready):
        service=None
        try:
            service=OpenAIService()
            with st.spinner("Generating management summary from calculated facts…"):
                rr["summary"]=leadership_summary(service,stats,rr["sla"])
                rr["summary_model"]=service.model
                persist()
        except AIError as e: st.error(str(e))
        finally:
            if service: add_usage(service)
    if rr["summary"]:
        st.caption(f"Generated by {rr['summary_model']} · Validate narrative against calculated facts above.")
        st.markdown(rr["summary"])
        st.download_button("Download AI leadership brief",report+"\n\nAI narrative (review required):\n"+rr["summary"],"leadership_brief.txt")

with defects:
    st.subheader("Defect action tracker")
    col1,col2,col3=st.columns(3)
    with col1: p=st.multiselect("Recorded priority",PRIORITIES,default=list(PRIORITIES))
    with col2: teams=st.multiselect("Component owner",sorted({r["component_owner"] for r in rows}))
    with col3: risk=st.selectbox("Risk filter",["All active","Escalations","Overdue","SLA breaches","Aging >30 days","Missing assignee","Missing due date"])
    filters={"All active":lambda r:True,"Escalations":lambda r:r["escalation"],"Overdue":lambda r:r["overdue"]>0,
             "SLA breaches":lambda r:r["sla_breach"],"Aging >30 days":lambda r:r["age"]>30,
             "Missing assignee":lambda r:not r["owner"],"Missing due date":lambda r:not r["due"]}
    view=ranked([r for r in active if r["priority"] in p and (not teams or r["component_owner"] in teams) and filters[risk](r)])
    cols=["id","description","priority","recommended","recommendation_source","priority_reason","owner","component_owner","age","days_since_update","due","overdue","sla_status","sla_days_exceeded","actions","ai_action"]
    st.write(f"{len(view)} matching active defects")
    st.dataframe(pd.DataFrame(view,columns=cols),hide_index=True,width="stretch")
    st.download_button("Download filtered action tracker",safe_csv(pd.DataFrame(view,columns=cols)),"action_tracker.csv","text/csv")

with ai_tab:
    st.subheader("AI severity and RCA assessment")
    st.write("OpenAI reads the defect description, customer-impact indicator and six RCA fields. It proposes severity, reasons, RCA documentation quality and a follow-up action. The original priority is retained.")
    scope=st.radio("Scope",["Active defects","All defects"],horizontal=True)
    pending=[r for r in (active if scope=="Active defects" else rows) if r["id"] not in rr["ai"]]
    pending=ranked(pending)
    amount=st.selectbox("Maximum new records to review",["10","25","50","100","All pending"],index=0)
    target=pending if amount=="All pending" else pending[:int(amount)]
    mismatch=bool(rr["ai_model"] and rr["ai_model"]!=model)
    if mismatch: st.warning("This run already contains reviews from another model. Generate a new run to use the configured model.")
    st.caption(f"{len(pending)} unreviewed in scope · {len(target)} selected · up to 15 records per API call. Start with 10; full runs may take time and incur API charges.")
    if st.button("Run OpenAI review",type="primary",disabled=not ready or not target or mismatch):
        service=None
        progress=st.progress(0,text="Starting OpenAI review")
        processed=0
        failure=""
        start_time=time.perf_counter()
        try:
            service=OpenAIService()
            for i in range(0,len(target),15):
                batch=target[i:i+15]
                results=review_batch(service,batch)
                rr["ai"].update(results)
                rr["ai_model"]=service.model
                rr["summary"]=""  # A change to recommendations invalidates the previous report.
                rr["summary_model"]=None
                persist()
                processed+=len(batch)
                progress.progress(processed/len(target),text=f"Reviewed {processed}/{len(target)}")
        except AIError as e:
            failure=f"{e} Completed {processed} records were saved. Click again to resume remaining records."
            st.error(failure)
        finally:
            rr["ai_seconds"]+=time.perf_counter()-start_time
            if service: add_usage(service)
        if processed:
            st.session_state.ai_notice=failure or f"Saved {processed} OpenAI reviews. Partial successful batches remain available."
            st.rerun()
    if "ai_notice" in st.session_state:
        st.info(st.session_state.pop("ai_notice"))
    ai_records=[r for r in rows if r["recommendation_source"]=="OpenAI"]
    if ai_records:
        st.caption(f"Review model: {rr['ai_model']}")
        fields=["id","description","priority","recommended","priority_reason","rca_score","rca_quality","rca_feedback","ai_action"]
        st.dataframe(pd.DataFrame(ai_records)[fields],hide_index=True,width="stretch")
        st.download_button("Download AI assessments",safe_csv(pd.DataFrame(ai_records)[fields]),"openai_assessments.csv","text/csv")
    else: st.info("No OpenAI assessment yet. The baseline uses synthetic reference labels, not AI.")

with escal:
    st.subheader("Escalation candidates — PMO review")
    st.caption("OR rules: recorded/recommended P0, aging >30 days, due-date overdue >7 days, customer impact, or reopened >3. SLA breaches are tracked separately.")
    candidates=ranked([r for r in active if r["escalation"]])
    fields=["id","priority","recommended","recommendation_source","owner","component_owner","reasons","sla_status"]
    a=pd.DataFrame(candidates,columns=fields)
    st.dataframe(a,hide_index=True,width="stretch")
    st.download_button("Download escalation list",safe_csv(a),"escalations.csv","text/csv")
    if candidates:
        with st.form("approval"):
            defect=st.selectbox("Defect to review",[r["id"] for r in candidates])
            reviewer=st.text_input("PMO reviewer (self-declared demo identity)",max_chars=100)
            decision=st.radio("Decision",["Approve","Reject"],horizontal=True)
            note=st.text_area("Reason",max_chars=1000)
            submitted=st.form_submit_button("Record local decision")
            if submitted:
                try:
                    storage.record_decision(rid,defect,decision,reviewer,note)
                    st.success("Saved locally. No Jira change or outbound communication.")
                except ValueError as e: st.error(str(e))
    audit=pd.DataFrame(storage.decisions(rid))
    st.subheader("Decision audit history")
    st.dataframe(audit,hide_index=True,width="stretch")
    if not audit.empty: st.download_button("Download decisions",safe_csv(audit),"approval_audit.csv","text/csv")

with rca:
    st.subheader("RCA documentation assessment")
    st.caption("Completeness = non-empty, non-placeholder fields ÷ 6. OpenAI quality is separate, advisory and not proof of technical correctness.")
    rca_data=pd.DataFrame(active)
    if not rca_data.empty:
        rca_data["completeness_pct"]=(rca_data["rca_score"]/6*100).round(1)
        fields=["id","component_owner","completeness_pct","rca_missing","rca_quality","rca_feedback","ai_action"]
        st.dataframe(rca_data[fields],hide_index=True,width="stretch")
        st.download_button("Download RCA assessment",safe_csv(rca_data[fields]),"rca_assessment.csv","text/csv")

with chat:
    st.subheader("Conversational PMO agent")
    st.caption("The model plans up to four allowlisted read-only queries. Python executes them against the current review; OpenAI writes a grounded answer. No arbitrary SQL, code, or external tools.")
    st.write("Try: **Which teams have the most SLA breaches?** · **Why is DEF-0001 flagged?** · **Draft an escalation email for top P0 defects.** · **Review the RCA for DEF-0002.**")
    if "chat" not in st.session_state: st.session_state.chat=[]
    if st.button("Clear conversation"):
        st.session_state.chat=[]
    for entry in st.session_state.chat:
        with st.chat_message(entry["role"]):
            st.markdown(entry["content"])
            if "evidence" in entry:
                with st.expander("Tool evidence (calculated locally)"): st.json(entry["evidence"])
    if question:=st.chat_input("Ask a question about the current synthetic review",disabled=not ready,max_chars=1500):
        previous=[{k:x[k] for k in ("role","content")} for x in st.session_state.chat][-6:]
        service=None
        answered=False
        try:
            service=OpenAIService()
            with st.spinner("Planning queries, retrieving defect evidence, drafting answer…"):
                answer,evidence=ask(service,question,rows,as_of,rr["sla"],previous)
            st.session_state.chat.extend([{"role":"user","content":question},{"role":"assistant","content":answer,"evidence":evidence}])
            answered=True
        except AIError as e: st.error(str(e))
        finally:
            if service: add_usage(service)
        if answered:
            st.rerun()
    if st.session_state.chat:
        st.download_button("Download conversation",json.dumps(st.session_state.chat,indent=2),"agent_conversation.json","application/json")

with eval_tab:
    st.subheader("POC success criteria")
    st.table(pd.DataFrame([
        ("50–70% reduction in manual defect review effort","Measure equivalent end-to-end review; no savings claimed."),
        ("Automated aging and overdue identification","Deterministic calculations."),
        ("Automated governance reports and management summaries","Calculated report + OpenAI narrative."),
        ("Improved escalation/SLA visibility","Dashboard, candidates, drill-down and local decisions."),
        ("Consistent RCA assessment framework","Six-field completeness + OpenAI qualitative review."),
        ("Secure/compliant operation within enterprise policies","Synthetic-only demonstration. Enterprise approval and controls pending."),
    ],columns=["Success criterion","Evidence / limitation"]))
    e=evaluation(rows)
    c1,c2,c3=st.columns(3)
    c1.metric("AI records reviewed",f"{e['ai_reviewed']}/{e['total']}")
    c2.metric("AI vs synthetic label agreement",f"{e['agreement']:.1%}" if e["agreement"] is not None else "Not measured")
    c3.metric("AI batch wall time",f"{rr['ai_seconds']:.1f}s")
    st.caption("Synthetic scenario labels are not independent SME labels; agreement is a smoke metric, not production accuracy.")
    st.write(f"API calls: {rr['usage']['calls']} · Input tokens reported: {rr['usage']['input_tokens']:,} · Output tokens reported: {rr['usage']['output_tokens']:,}. Calls include failed attempts; token counts only where returned by API. Check your OpenAI billing dashboard for actual cost.")
    with st.form("eval"):
        manual=st.number_input("Measured manual review time (minutes)",min_value=0.0,step=1.0)
        assisted=st.number_input("Measured AI-assisted end-to-end time, including human verification (minutes)",min_value=0.0,step=1.0)
        same=st.checkbox("Both times were measured on equivalent scope")
        save=st.form_submit_button("Calculate and save measured result")
        if save:
            if not same or manual<=0 or assisted<=0: st.error("Confirm equivalent scope and enter positive measured times.")
            else:
                saved=storage.save_evaluation(rid,manual,assisted)
                st.metric("Measured effort reduction (user-reported)",f"{saved:.1f}%")
                st.write("Above target range" if saved>70 else "Within 50–70% target" if saved>=50 else "Below target")
    history=pd.DataFrame(storage.evaluations(rid))
    if not history.empty:
        st.dataframe(history,hide_index=True,width="stretch")
        st.download_button("Download evaluation results",safe_csv(history),"evaluation.csv","text/csv")
    st.info("Local demo: loopback binding, no real-data import, no external writes, no credential logging, explicit API consent, schema validation and bounded tools. OpenAI requests use store=False; this is not a guarantee of zero provider retention. No enterprise auth/RBAC, encryption-at-rest or compliance certification.")
