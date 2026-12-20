"""Versioned intelligence snapshots in the existing local SQLite volume."""
import json
import logging
import re
from contextlib import closing, contextmanager
from datetime import datetime, timezone

from fastapi import BackgroundTasks, Depends, HTTPException, Response

from layer4_agent.app.memory.sqlite_store import get_connection

log = logging.getLogger(__name__)


@contextmanager
def transaction():
    with closing(get_connection()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        yield db


def now():
    return datetime.now(timezone.utc).isoformat()


def initialize_archive():
    # The Windows container runs one API worker. Recover incomplete jobs on restart.
    with transaction() as db:
        existing = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='report_versions'").fetchone()
        db.execute("""CREATE TABLE IF NOT EXISTS report_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL,
            saved_at TEXT NOT NULL, source TEXT NOT NULL, state TEXT NOT NULL,
            extraction TEXT NOT NULL, threat TEXT)""")
        db.execute("CREATE INDEX IF NOT EXISTS report_session ON report_versions(session_id, id)")
        db.execute("UPDATE report_versions SET state='interrupted' WHERE state='processing'")
        if existing:
            return
        # Old releases used bare sender IDs. Never attribute these to a future registrant.
        owners = db.execute("""SELECT DISTINCT u.id,u.role FROM web_users u
            LEFT JOIN user_telegram_configs c ON c.user_id=u.id
            WHERE u.role='user' OR c.user_id IS NOT NULL""").fetchall()
        if len(owners) != 1 or owners[0]['role'] != 'user':
            return
        uid = owners[0]['id']
        if not db.execute("SELECT 1 FROM user_telegram_configs WHERE user_id=? AND is_active=1", (uid,)).fetchone():
            return
        prefix = f"tg:{uid}:"
        for table in ('conversation', 'conversation_turns'):
            db.execute(f"""UPDATE {table} SET session_id=? || session_id
                        WHERE channel='telegram' AND session_id<>'' AND session_id NOT GLOB '*[^0-9]*'""", (prefix,))
        for row in db.execute('SELECT * FROM intelligence_reports ORDER BY created_at,id').fetchall():
            old = row['session_id']
            if not old.isdecimal():
                continue
            try:
                data = json.loads(row['report_json'])
                if not isinstance(data, dict) or not isinstance(data.get('raw_conversation'), list):
                    continue
            except (ValueError, TypeError):
                continue
            data['session_id'] = key = prefix + old
            encoded = json.dumps(data)
            db.execute("UPDATE intelligence_reports SET session_id=?, report_json=? WHERE id=?",
                       (key, encoded, row['id']))
            db.execute("""INSERT INTO report_versions(session_id,saved_at,source,state,extraction)
                       VALUES(?,?,'import','legacy',?)""", (key, row['created_at'], encoded))


def begin(db, report, source):
    return db.execute("""INSERT INTO report_versions(session_id,saved_at,source,state,extraction)
                         VALUES(?,?,?,'processing',?)""",
                      (report['session_id'], now(), source, json.dumps(report))).lastrowid


def analyze(version, report, retry=False):
    """Use the exact captured turns, even when more messages arrive during a retry."""
    try:
        from layer6_threat_intelligence.analyzer import run_layer6
        if retry:
            from layer5_intelligence.extractor import enrich_with_ollama
            extra = enrich_with_ollama(report['raw_conversation'], report['entities'], report['tactics'])
            if extra.get('fallback'):
                report['analysis_mode'] = 'retained'
            else:
                report.update(scam_type=extra['scam_type'], confidence_note=extra['confidence_note'],
                              tactics=sorted(set(report['tactics'] + extra['additional_tactics'])),
                              analysis_mode='ai')
            with transaction() as db:
                if not db.execute("UPDATE report_versions SET extraction=? WHERE id=?",
                                  (json.dumps(report), version)).rowcount:
                    return
        threat = run_layer6(report['session_id'], report=report)
        if not threat:
            raise ValueError("Missing threat profile")
        with transaction() as db:
            db.execute("UPDATE report_versions SET state='complete', threat=? WHERE id=?",
                       (json.dumps(threat), version))
        return threat
    except Exception:
        log.exception("Intelligence analysis failed for version %s", version)
        with transaction() as db:
            db.execute("UPDATE report_versions SET state='failed' WHERE id=?", (version,))
        return None


def mask(value):
    if not isinstance(value, str):
        return value
    return re.sub(r'https?://\S+|www\.\S+|[\w.+-]+@[\w.-]+|\+?\d(?:[ ()-]*\d){5,}',
                  '[hidden]', value, flags=re.I)


def public_report(row):
    data = json.loads(row['extraction'])
    threat = json.loads(row['threat']) if row['threat'] else None
    entities = {k: [mask(v) if k == 'bank_names' else '[hidden]' for v in values]
                for k, values in data.get('entities', {}).items()}
    mode = data.get('analysis_mode') or ('rules' if 'rule-based' in data.get('confidence_note','') else 'unknown')
    result = dict(id=row['id'], chat_suffix=row['session_id'].rsplit(':', 1)[-1][-4:], saved_at=row['saved_at'], source=row['source'], state=row['state'],
                  captured_at=data.get('timestamp'), turns=data.get('conversation_turns'),
                  persona=data.get('agent_persona_used'), probability=data.get('final_p_scam'),
                  scam_type=mask(data.get('scam_type')), note=mask(data.get('confidence_note')),
                  tactics=[mask(v) for v in data.get('tactics', [])], mode=mode, entities=entities,
                  timeline={k: mask(v) for k,v in data.get('timeline',{}).items()}, threat=None)
    if threat:
        result['threat'] = dict(score=threat['threat_score'], severity=threat['severity'],
            summary=mask(threat['llm_summary']), action=mask(threat['recommended_action']),
            behavior={k:v for k,v in threat['behavioral_profile'].items() if k != 'average_reply_gap'}, mode=threat['analysis_mode'],
            linked=len(threat['campaign']['linked_sessions']), shared=len(threat['campaign']['shared_artifacts']))
    return result


def install_reports(app, current_user):
    initialize_archive()

    def scope(user=Depends(current_user)):
        with closing(get_connection()) as db:
            row = db.execute("SELECT id FROM web_users WHERE username=? AND role='user'",
                             (user['username'],)).fetchone()
        if not row or user['role'] != 'user':
            raise HTTPException(403, "Consumer account required")
        return f"tg:{row['id']}:%"

    @app.get('/api/v1/reports')
    def reports(response: Response, owner=Depends(scope)):
        response.headers['Cache-Control'] = 'no-store'
        with closing(get_connection()) as db:
            return [dict(r) for r in db.execute("""
                SELECT id,saved_at,state,source,substr(session_id,-4) chat_suffix,json_extract(extraction,'$.agent_persona_used') persona,
                json_extract(threat,'$.severity') severity FROM report_versions
                WHERE session_id LIKE ? ORDER BY id DESC""", (owner,))]

    def lookup(db, version, owner):
        row = db.execute("SELECT * FROM report_versions WHERE id=? AND session_id LIKE ?",
                         (version, owner)).fetchone()
        if not row:
            raise HTTPException(404, "No such report")
        return row

    @app.get('/api/v1/reports/{version}')
    def detail(version: int, response: Response, owner=Depends(scope)):
        response.headers['Cache-Control'] = 'no-store'
        with closing(get_connection()) as db:
            return public_report(lookup(db, version, owner))

    @app.post('/api/v1/reports/{version}/reanalyze', status_code=202)
    def retry(version: int, tasks: BackgroundTasks, owner=Depends(scope)):
        with transaction() as db:
            row = lookup(db, version, owner)
            if db.execute("SELECT 1 FROM report_versions WHERE session_id LIKE ? AND state='processing'",
                          (owner,)).fetchone():
                raise HTTPException(409, "Analysis already in progress")
            report = json.loads(row['extraction'])
            new_id = begin(db, report, 'retry')
        tasks.add_task(analyze, new_id, report, True)
        return {'id': new_id}
