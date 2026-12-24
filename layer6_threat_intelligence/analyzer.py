# layer6_threat_intelligence/analyzer.py

import json
import os
from local_intelligence import generate

from layer4_agent.app.memory.sqlite_store import (
    get_conversation,
    get_report,
    get_connection
)

from layer6_threat_intelligence.schemas import (
    BehavioralProfile,
    CampaignMatch,
    ThreatIntelligence
)

_ollama_base = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
OLLAMA_URL = f"{_ollama_base}/api/generate"
OLLAMA_MODEL = "qwen3:8b"


# ==========================================================
# Campaign Matcher
# ==========================================================

def find_related_sessions(report):

    conn = get_connection()
    cursor = conn.cursor()

    linked_sessions = set()
    shared_artifacts = []

    entities = report.get("entities", {})

    search_items = (
        entities.get("upi_ids", [])
        + entities.get("phone_numbers", [])
        + entities.get("urls", [])
        + entities.get("account_numbers", [])
    )

    key = str(report["session_id"])
    prefix = key.rpartition(":")[0] + ":%" if key.startswith("tg:") else ":%"
    cursor.execute("""SELECT session_id, report_json FROM intelligence_reports
                      WHERE session_id LIKE ? AND session_id != ?""", (prefix, key))

    rows = cursor.fetchall()

    for row in rows:

        other = json.loads(row["report_json"]).get("entities", {})
        indicators = {item for field in ("upi_ids", "phone_numbers", "urls", "account_numbers")
                      for item in other.get(field, [])}

        for artifact in search_items:

            if artifact and artifact in indicators:
                linked_sessions.add(row["session_id"])
                shared_artifacts.append(artifact)

    conn.close()

    return CampaignMatch(
        linked_sessions=list(linked_sessions),
        shared_artifacts=list(set(shared_artifacts))
    )


# ==========================================================
# Behavioral Analysis
# ==========================================================

def build_behavior_profile(conversation):

    urgency_words = [
        "urgent",
        "immediately",
        "hurry",
        "fast",
        "today",
        "now"
    ]

    authority_words = [
        "bank",
        "police",
        "officer",
        "government",
        "rbi",
        "manager",
        "customer care"
    ]

    scammer_messages = []

    for turn in conversation:

        sender = turn["sender"].lower()

        if sender == "scammer":
            scammer_messages.append(turn)

    total = max(1, len(scammer_messages))

    urgency_hits = 0
    authority_hits = 0
    questions = 0
    skipped = 0

    for i, msg in enumerate(scammer_messages):

        text = msg["message"].lower()

        if any(word in text for word in urgency_words):
            urgency_hits += 1

        if any(word in text for word in authority_words):
            authority_hits += 1

        if "?" in text:

            questions += 1

            if i + 1 < len(scammer_messages):

                next_text = scammer_messages[i + 1]["message"]

                if "?" in next_text:
                    skipped += 1

    return BehavioralProfile(

        average_reply_gap=2.0,

        urgency_score=round(
            urgency_hits / total,
            2
        ),

        authority_score=round(
            authority_hits / total,
            2
        ),

        question_skip_rate=round(
            skipped / max(1, questions),
            2
        )
    )


# ==========================================================
# Ollama Threat Analyst
# ==========================================================

def llm_analysis(report):

    prompt = f"""
You are a cyber threat intelligence analyst.

Analyze this scam report.

Return ONLY valid JSON.

{{
    "summary":"Short analyst summary.",
    "recommendation":"Recommended SOC action."
}}

Report:

{json.dumps(report, indent=2)}
"""

    try:

        return generate(OLLAMA_URL, OLLAMA_MODEL, prompt, 6)

    except Exception as e:

        print(
            f"[Layer6] Ollama failed -> {e}"
        )

        return {
            "fallback": True,
            "summary": "Rule-based analysis only.",

            "recommendation":
            "Manual analyst review recommended."
        }


# ==========================================================
# Threat Score
# ==========================================================

def calculate_threat_score(

    p_scam,

    behavior,

    campaign

):

    score = 0

    score += p_scam * 50

    score += behavior.urgency_score * 15

    score += behavior.authority_score * 15

    score += behavior.question_skip_rate * 10

    score += min(
        len(campaign.linked_sessions),
        5
    ) * 2

    return round(
        min(score, 100),
        2
    )


# ==========================================================
# Main Layer 6 Pipeline
# ==========================================================

def run_layer6(session_id, report=None):

    report = report or get_report(session_id)

    if not report:

        return None

    conversation = report.get("raw_conversation") or get_conversation(session_id)

    campaign = find_related_sessions(
        report
    )

    behavior = build_behavior_profile(
        conversation
    )

    credential = report.get("credential_turn") is not None
    if credential and report.get("analysis_mode") == "rules":
        llm = dict(fallback=True, summary="The sender requested a private credential.",
                   recommendation="Do not disclose credentials. Verify through the official provider.")
    else:
        llm = llm_analysis(report)

    threat_score = calculate_threat_score(

        report["final_p_scam"],

        behavior,

        campaign

    )

    if credential:
        # Policy floor for direct disclosure requests. Keep the original ML score.
        threat_score = max(60, threat_score)
    if threat_score >= 80:
        severity = "CRITICAL"

    elif threat_score >= 60:
        severity = "HIGH"

    elif threat_score >= 40:
        severity = "MEDIUM"

    else:
        severity = "LOW"

    final_report = ThreatIntelligence(

        session_id=session_id,

        threat_score=threat_score,

        severity=severity,

        campaign=campaign,

        behavioral_profile=behavior,

        llm_summary=llm["summary"],

        recommended_action=llm[
            "recommendation"
        ]

    )

    return {**final_report.dict(), "analysis_mode": "rules" if llm.get("fallback") else "ai"}