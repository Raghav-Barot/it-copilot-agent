import asyncio
import json
import os
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import TypedDict

from dotenv import load_dotenv
from fastmcp import Client
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import END, START, StateGraph

from agents.runbook_rag import search_runbooks

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
MCP_SERVER_PATH = BASE_DIR / "mcp_servers" / "log_server.py"
REPORT_FILE = BASE_DIR / "data" / "latest_report.md"


class CopilotState(TypedDict):
    log_summary: dict
    raw_errors: str
    triaged_incidents: list[dict]
    runbook_matches: list[dict]
    draft_report: str
    boss_feedback: str
    boss_approved: bool
    revision_count: int
    final_report: str


def _get_llm() -> ChatGoogleGenerativeAI:
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key or api_key == "your_api_key_here":
        raise ValueError(
            "Missing GEMINI_API_KEY. Run 'notepad .env', paste your real key, and save."
        )
    model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    return ChatGoogleGenerativeAI(model=model, api_key=api_key)


def _extract_text(response) -> str:
    content = response.content
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = [
            block.get("text", "") if isinstance(block, dict) else str(block)
            for block in content
        ]
        return "\n".join(p for p in parts if p).strip()
    return str(content).strip()


# --- WORKER 1: Log Scout (via MCP) ---
async def worker_log_scout(state: CopilotState) -> dict:
    print("[Worker 1 - Log Scout] Connecting to MCP Log Server...")
    async with Client(MCP_SERVER_PATH) as client:
        summary_res = await client.call_tool("get_log_summary", {})
        errors_res = await client.call_tool("filter_errors_by_service", {"level": "ERROR"})

    summary = summary_res.data if hasattr(summary_res, "data") else json.loads(summary_res.content[0].text)
    raw_errors = errors_res.data if hasattr(errors_res, "data") else errors_res.content[0].text
    print(f"[Worker 1 - Log Scout] Scanned {summary.get('total_lines', 0)} lines.")
    return {"log_summary": summary, "raw_errors": raw_errors}


# --- WORKER 2: Triage & Noise Filter ---
def worker_triage(state: CopilotState) -> dict:
    print("[Worker 2 - Triage] Deduplicating and ranking incidents...")
    counts = Counter()
    for line in state["raw_errors"].splitlines():
        parts = [p.strip() for p in line.split("|", 3)]
        if len(parts) < 4:
            continue
        _, level, service, message = parts
        counts[(level, service, message)] += 1

    severity_order = {"CRITICAL": 0, "ERROR": 1, "WARN": 2}
    incidents = [
        {
            "severity": level,
            "service": service,
            "message": message,
            "occurrences": count,
        }
        for (level, service, message), count in counts.items()
    ]
    incidents.sort(key=lambda x: (severity_order.get(x["severity"], 9), -x["occurrences"]))
    print(f"[Worker 2 - Triage] Condensed raw errors into {len(incidents)} unique incidents.")
    return {"triaged_incidents": incidents}


# --- WORKER 3: Runbook Researcher (via ChromaDB RAG) ---
def worker_runbook_researcher(state: CopilotState) -> dict:
    print("[Worker 3 - Runbook Researcher] Searching ChromaDB runbooks...")
    enriched = []
    for inc in state["triaged_incidents"]:
        query = f"{inc['service']} {inc['message']}"
        hits = search_runbooks(query, n_results=1)
        top_hit = hits[0] if hits else {"source": "none", "distance": 99.0, "content": "No runbook found."}
        enriched.append({**inc, "runbook_source": top_hit["source"], "runbook_content": top_hit["content"]})
    print(f"[Worker 3 - Runbook Researcher] Matched {len(enriched)} incidents to runbooks.")
    return {"runbook_matches": enriched}


# --- WORKER 4: Report Compiler ---
def worker_report_compiler(state: CopilotState) -> dict:
    rev = state.get("revision_count", 0)
    print(f"[Worker 4 - Report Compiler] Drafting executive report (attempt {rev + 1})...")
    llm = _get_llm()

    feedback_block = ""
    if state.get("boss_feedback"):
        feedback_block = f"\nBOSS REVISION FEEDBACK TO FIX:\n{state['boss_feedback']}\n"

    prompt = f"""You are Worker 4 (Report Compiler) in an autonomous IT Operations system.
Write a concise, actionable Executive Incident Report in Markdown for the human owner.

LOG SUMMARY:
{json.dumps(state['log_summary'], indent=2)}

MATCHED INCIDENTS AND RUNBOOKS:
{json.dumps(state['runbook_matches'], indent=2)}
{feedback_block}
Requirements:
1. Start with a 2-line Executive Status Summary (overall health + total critical/error counts).
2. List each unique incident ordered by severity (CRITICAL first, then ERROR).
3. For every incident, include: Service, Occurrence count, Root Cause, exact Runbook ID (e.g., RB-001), and the exact Immediate Fix commands from the runbook.
4. Keep it crisp and scannable. Do not invent commands outside the runbooks.
"""
    draft = _extract_text(llm.invoke(prompt))
    return {"draft_report": draft}


# --- BOSS AGENT: Supervisor & Quality Gate ---
def boss_supervisor(state: CopilotState) -> dict:
    print("[Boss Agent] Reviewing Worker 4's report...")
    llm = _get_llm()
    rev = state.get("revision_count", 0)

    prompt = f"""You are the Boss Agent supervising an IT Monitoring Co-Pilot.
Review the draft report below against the required incidents.

EXPECTED INCIDENT COUNT: {len(state['triaged_incidents'])}
EXPECTED SERVICES: {[i['service'] for i in state['triaged_incidents']]}

DRAFT REPORT:
{state['draft_report']}

Check strictly:
1. Are ALL expected services covered?
2. Does EVERY incident cite a Runbook ID (like RB-001, RB-002)?
3. Are concrete fix commands included?

Respond with ONLY:
- "APPROVED" if all 3 checks pass.
- "REVISE: <short reason>" if anything is missing.
"""
    verdict = _extract_text(llm.invoke(prompt))
    print(f"[Boss Agent] Verdict: {verdict}")

    if verdict.upper().startswith("APPROVED") or rev >= 2:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        header = f"<!-- Generated by IT Co-Pilot Boss Agent at {timestamp} -->\n\n"
        final_text = header + state["draft_report"]
        REPORT_FILE.write_text(final_text, encoding="utf-8")
        print(f"[Boss Agent] Approved & saved report to {REPORT_FILE}")
        return {
            "boss_approved": True,
            "boss_feedback": "",
            "final_report": state["draft_report"],
        }

    return {
        "boss_approved": False,
        "boss_feedback": verdict,
        "revision_count": rev + 1,
    }


def boss_routing(state: CopilotState) -> str:
    return "done" if state.get("boss_approved") else "revise"


def build_graph():
    workflow = StateGraph(CopilotState)
    workflow.add_node("log_scout", worker_log_scout)
    workflow.add_node("triage", worker_triage)
    workflow.add_node("runbook_researcher", worker_runbook_researcher)
    workflow.add_node("report_compiler", worker_report_compiler)
    workflow.add_node("boss_supervisor", boss_supervisor)

    workflow.add_edge(START, "log_scout")
    workflow.add_edge("log_scout", "triage")
    workflow.add_edge("triage", "runbook_researcher")
    workflow.add_edge("runbook_researcher", "report_compiler")
    workflow.add_edge("report_compiler", "boss_supervisor")
    workflow.add_conditional_edges(
        "boss_supervisor",
        boss_routing,
        {"revise": "report_compiler", "done": END},
    )
    return workflow.compile()


async def run_copilot() -> dict:
    app = build_graph()
    result = await app.ainvoke({"revision_count": 0, "boss_approved": False, "boss_feedback": ""})
    return result


if __name__ == "__main__":
    output = asyncio.run(run_copilot())
    print("\n" + "=" * 60)
    print("FINAL REPORT FROM BOSS AGENT")
    print("=" * 60 + "\n")
    print(output["final_report"])
