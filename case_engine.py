"""Free-tier optimized single-run Case Intelligence Engine."""
import hashlib, json, logging, os, re, sqlite3, time
from typing import Any, Dict, List, Optional
from fastapi import HTTPException
from pydantic import BaseModel, Field
from case_workspace import DB_PATH, assert_case, list_documents
import supabase_repository as sb
from llm_router import route_task, call_groq, call_gemini, GROQ_FALLBACK_MODEL
from rag_pipeline import search

logger = logging.getLogger("case_engine")
ANALYSIS_VERSION = "v2"


class CanonicalIntelligenceSchema(BaseModel):
    summary: str = ""
    parties: list = Field(default_factory=list)
    important_facts: list = Field(default_factory=list)
    legal_issues: list = Field(default_factory=list)
    timeline: list = Field(default_factory=list)
    evidence: list = Field(default_factory=list)
    claims: list = Field(default_factory=list)
    contradictions: list = Field(default_factory=list)
    statutes: list = Field(default_factory=list)
    unresolved_questions: list = Field(default_factory=list)


def init_case_engine_db():
    if sb.enabled(): return
    with sqlite3.connect(DB_PATH) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS case_intelligence_cache(
          case_id TEXT NOT NULL, user_id INTEGER NOT NULL, document_fingerprint TEXT NOT NULL,
          payload TEXT NOT NULL, updated_at INTEGER NOT NULL, PRIMARY KEY(case_id,user_id))"""); db.commit()


def _fingerprint(user_id, case_id):
    docs=list_documents(user_id,case_id)
    raw='|'.join(f"{d.get('id')}:{d.get('size_bytes')}:{d.get('created_at','')}" for d in docs)
    return hashlib.sha256(raw.encode()).hexdigest()


def get_intelligence(user_id,case_id):
    assert_case(user_id,case_id); fp=_fingerprint(user_id,case_id)
    if sb.enabled():
        row=sb.cache_get(user_id,case_id,'case_intelligence')
        if not row:return {'status':'missing','stale':True,'intelligence':None}
        data=row.get('payload'); stale=row.get('fingerprint')!=fp
        return {'status':'stale' if stale else 'ready','stale':stale,'updated_at':row.get('updated_at'),'intelligence':data}
    with sqlite3.connect(DB_PATH) as db: row=db.execute('SELECT document_fingerprint,payload,updated_at FROM case_intelligence_cache WHERE case_id=? AND user_id=?',(case_id,user_id)).fetchone()
    if not row:return {'status':'missing','stale':True,'intelligence':None}
    try:data=json.loads(row[1])
    except Exception:data=None
    stale=row[0]!=fp; return {'status':'stale' if stale else 'ready','stale':stale,'updated_at':row[2],'intelligence':data}


def _compact_context(user_id,case_id,embed,reranker,max_chars=12000):
    from private_case_rag import get_case_index,_paths,_ensure_embed_model
    # Disable re-ranker in low-memory / Render free mode to cut latency
    if os.getenv('LEXAI_LOW_MEMORY_MODE','false').lower() in {'1','true','yes','on'}:
        reranker = None
    embed=_ensure_embed_model(embed)
    idx,recs=get_case_index(user_id,case_id,embed); base,_=_paths(user_id,case_id)
    queries=[
      'material facts parties incident dates chronology',
      'evidence witness statement documentary exhibits',
      'contradictions inconsistent statements disputed facts',
      'legal issues sections acts statutes offences claims relief'
    ]
    chosen=[]; seen=set()
    for q in queries:
        try:
            hits=search(q,idx,recs,embed,top_k=4,rerank=reranker is not None,reranker_model=reranker,bm25_index_dir=str(base))
        except Exception:
            hits=search(q,idx,recs,embed,top_k=4,rerank=False,reranker_model=None,bm25_index_dir=str(base))
        for h in hits:
            key=(h.get('source_file'),h.get('raw_text') or h.get('text'))
            if key not in seen: seen.add(key); chosen.append(h)
    parts=[]; total=0
    for h in chosen:
        page=next((r.get('page') for r in recs if r.get('source_file')==h.get('source_file') and r.get('raw_text')==h.get('raw_text')),None)
        txt=(h.get('raw_text') or h.get('text') or '')[:1500]
        block=f"SOURCE: {h.get('source_file')} | PAGE: {page or '-'}\n{txt}"
        if total+len(block)>max_chars:break
        parts.append(block); total+=len(block)
    return '\n\n'.join(parts)


def _extract_json_candidate(raw):
    """Extract the most likely JSON object from provider output."""
    text=(raw or '').strip().lstrip('\ufeff')
    text=re.sub(r'^```(?:json|javascript|js)?\s*', '', text, flags=re.I)
    text=re.sub(r'\s*```\s*$', '', text).strip()
    start=text.find('{')
    if start < 0: return text
    depth=0; in_string=False; escape=False
    for i,ch in enumerate(text[start:], start=start):
        if in_string:
            if escape: escape=False
            elif ch=='\\': escape=True
            elif ch=='"': in_string=False
            continue
        if ch=='"': in_string=True
        elif ch=='{': depth+=1
        elif ch=='}':
            depth-=1
            if depth==0: return text[start:i+1]
    return text[start:]


def _repair_json_text(raw):
    """Conservative repair for common LLM JSON mistakes; never executes provider text."""
    text=_extract_json_candidate(raw)
    text=text.replace('“','"').replace('”','"').replace('’',"'").replace('‘',"'")
    text=re.sub(r',\s*([}\]])', r'\1', text)
    opens=[]; in_string=False; escape=False
    for ch in text:
        if in_string:
            if escape: escape=False
            elif ch=='\\': escape=True
            elif ch=='"': in_string=False
            continue
        if ch=='"': in_string=True
        elif ch in '{[': opens.append(ch)
        elif ch=='}' and opens and opens[-1]=='{': opens.pop()
        elif ch==']' and opens and opens[-1]=='[': opens.pop()
    if in_string: text+='"'
    for ch in reversed(opens): text += '}' if ch=='{' else ']'
    return text


def _parse_structured(raw):
    candidate=_extract_json_candidate(raw)
    try: return json.loads(candidate), False
    except Exception:
        repaired=_repair_json_text(raw)
        try: return json.loads(repaired), True
        except Exception as exc: raise ValueError(str(exc)) from exc


def _first_present(data, *keys):
    for key in keys:
        if key in data and data.get(key) not in (None, '', [], {}):
            return data.get(key)
    return None


def _as_list(value):
    if value is None: return []
    if isinstance(value, list): return value
    if isinstance(value, dict): return [value]
    return [value] if str(value).strip() else []


def _pick(item, *keys, default=''):
    if not isinstance(item, dict): return default
    for key in keys:
        value=item.get(key)
        if value not in (None, ''): return value
    return default


def _normalize_timeline(items):
    out=[]
    for raw in _as_list(items):
        if isinstance(raw, str): raw={'event':raw}
        if not isinstance(raw, dict): continue
        event=_pick(raw,'event','description','fact','action','detail','text')
        if not str(event).strip(): continue
        out.append({
            'date':_pick(raw,'date','event_date','when','day'),
            'time':_pick(raw,'time','event_time', default=None),
            'event':str(event).strip(),
            'source_file':_pick(raw,'source_file','source','document','filename','file'),
            'page':_pick(raw,'page','page_number','source_page', default=None),
        })
    return out


def _normalize_evidence(items):
    out=[]
    allowed={'testimonial','documentary','digital','forensic','physical','other'}
    for raw in _as_list(items):
        if isinstance(raw, str): raw={'summary':raw,'label':'Evidence item'}
        if not isinstance(raw, dict): continue
        summary=_pick(raw,'summary','description','item','evidence','text','fact')
        label=_pick(raw,'label','title','name','item') or (str(summary)[:80] if summary else 'Evidence item')
        if not str(summary or label).strip(): continue
        typ=str(_pick(raw,'type','evidence_type','category','role',default='other')).lower().replace('_',' ')
        aliases={'witness':'testimonial','witness statement':'testimonial','financial':'documentary','financial evidence':'documentary','electronic':'digital','electronic evidence':'digital','documentary evidence':'documentary','medical':'forensic','medical evidence':'forensic'}
        typ=aliases.get(typ,typ)
        if typ not in allowed: typ='other'
        out.append({
            'label':str(label).strip(), 'type':typ, 'summary':str(summary or label).strip(),
            'supports':str(_pick(raw,'supports','side','position',default='unknown')).lower(),
            'source_file':_pick(raw,'source_file','source','document','filename','file'),
            'page':_pick(raw,'page','page_number','source_page', default=None),
            'caveat':_pick(raw,'caveat','limitation','warning','qualification'),
        })
    return out


def _normalize_contradictions(items):
    out=[]
    for raw in _as_list(items):
        if isinstance(raw, str): raw={'issue':raw}
        if not isinstance(raw, dict): continue
        issue=_pick(raw,'issue','title','conflict','description','inconsistency')
        a=_pick(raw,'statement_a','claim_a','first_statement','source_a_text','a')
        b=_pick(raw,'statement_b','claim_b','second_statement','source_b_text','b')
        if not str(issue or a or b).strip(): continue
        out.append({
            'issue':str(issue or 'Potential inconsistency').strip(),
            'statement_a':str(a or '').strip(), 'source_a':_pick(raw,'source_a','document_a','source1','first_source'),
            'page_a':_pick(raw,'page_a','source_a_page','page1', default=None),
            'statement_b':str(b or '').strip(), 'source_b':_pick(raw,'source_b','document_b','source2','second_source'),
            'page_b':_pick(raw,'page_b','source_b_page','page2', default=None),
            'severity':str(_pick(raw,'severity','level',default='medium')).lower(),
            'explanation':_pick(raw,'explanation','why_it_matters','reason','analysis'),
        })
    return out


def _normalize_issues(items):
    out=[]
    for raw in _as_list(items):
        if isinstance(raw, str): raw={'issue':raw}
        if not isinstance(raw, dict): continue
        issue=_pick(raw,'issue','title','question','legal_issue','name','description')
        if not str(issue).strip(): continue
        out.append({
            'issue':str(issue).strip(),
            'basis':_pick(raw,'basis','reason','description','context'),
            'source_file':_pick(raw,'source_file','source','document','filename','file'),
            'page':_pick(raw,'page','page_number','source_page', default=None),
        })
    return out


def _normalize_intelligence(data):
    if not isinstance(data, dict): data={}
    # Accept common provider/schema variants instead of silently dropping useful arrays.
    data['summary']=str(_first_present(data,'summary','case_summary','executive_summary','overview') or '').strip()
    data['parties']=_as_list(_first_present(data,'parties','persons','participants'))
    data['important_facts']=_as_list(_first_present(data,'important_facts','material_facts','facts','key_facts'))
    data['legal_issues']=_normalize_issues(_first_present(data,'legal_issues','issues','key_issues','questions_of_law','issues_of_law'))
    data['timeline']=_normalize_timeline(_first_present(data,'timeline','timeline_events','events','chronology','procedural_history'))
    data['evidence']=_normalize_evidence(_first_present(data,'evidence','key_evidence','evidence_items','exhibits','supporting_evidence'))
    data['claims']=_as_list(_first_present(data,'claims','allegations','contentions'))
    data['contradictions']=_normalize_contradictions(_first_present(data,'contradictions','conflicts','inconsistencies','discrepancies'))
    data['statutes']=_as_list(_first_present(data,'statutes','provisions','legal_provisions','sections'))
    data['unresolved_questions']=_as_list(_first_present(data,'unresolved_questions','questions','open_questions','unknowns'))
    return data


def _structured_children_empty(data):
    return not any(data.get(k) for k in ('timeline','evidence','legal_issues'))


def _completeness(data):
    """Return a conservative structured-analysis completeness assessment."""
    summary_ok=len(str(data.get('summary') or '').strip()) >= 40
    present={k:bool(data.get(k)) for k in ('timeline','evidence','legal_issues')}
    child_count=sum(present.values())
    if not summary_ok or child_count==0:
        return {'status':'incomplete','summary_ok':summary_ok,'children':present,'score':child_count}
    if child_count < 2:
        return {'status':'partial','summary_ok':summary_ok,'children':present,'score':child_count}
    return {'status':'complete','summary_ok':summary_ok,'children':present,'score':child_count}


def _targeted_structure_fallback(context, client, previous_result):
    """One compact fallback call only when a rich summary exists but all child collections vanished."""
    schema='{"timeline":[{"date":"","time":null,"event":"","source_file":"","page":null}],"evidence":[{"label":"","type":"testimonial|digital|documentary|forensic|physical|other","summary":"","supports":"neutral|unknown|prosecution|defence","source_file":"","page":null,"caveat":""}],"contradictions":[{"issue":"","statement_a":"","source_a":"","page_a":null,"statement_b":"","source_b":"","page_b":null,"severity":"low|medium|high","explanation":""}],"legal_issues":[{"issue":"","basis":"","source_file":"","page":null}]}'
    prompt=("Extract ONLY the four structured collections below from the supplied case excerpts. Use only facts explicitly present. "
            "For judgments, court findings/orders may be documentary evidence and procedural events. If no genuine contradiction exists, return an empty contradictions array. "
            "Return one JSON object only. Schema:\n"+schema+"\n\nCASE EXCERPTS:\n"+context[:9000])
    result=route_task('case_intelligence', prompt, purpose='extract', groq_client=client, temperature=0.0, max_tokens=min(1000,int(os.getenv('TOKENS_CASE_INTELLIGENCE','1400'))))
    if not result.get('ok'): return None, result
    try:
        parsed,repaired=_parse_structured(result.get('text',''))
        normalized=_normalize_intelligence(parsed)
        return {k:normalized.get(k,[]) for k in ('timeline','evidence','contradictions','legal_issues')}, {**result,'local_repair':repaired}
    except Exception as exc:
        return None,{**result,'parse_error':str(exc)}


def _structured_repair_fallback(raw, schema, client, failed_provider):
    repair_prompt=('Repair the following malformed Case Intelligence output into ONE valid JSON object. Do not add facts, dates, parties, statutes, evidence, citations or conclusions that are not already present. Use empty arrays for missing sections. Return JSON only. Required schema:\n'+schema+'\n\nMALFORMED OUTPUT:\n'+(raw or '')[:10000])
    if failed_provider=='gemini':
        result=call_groq(client, repair_prompt, system_prompt='You repair JSON structure only. Never invent legal or factual content.', max_tokens=700, temperature=0.0)
    else:
        result=call_gemini(repair_prompt, purpose='extract', max_tokens=1400, temperature=0.0)
    if not result.get('ok'): return None, result
    try:
        data,repaired=_parse_structured(result.get('text',''))
        return _normalize_intelligence(data), {**result,'local_repair':repaired}
    except Exception as exc:
        return None, {**result,'parse_error':str(exc)}


def analyze_once(user_id, case_id, client, embed, reranker, progress=None):
    from private_case_rag import _ensure_embed_model
    progress = progress or (lambda stage, message=None: None)
    t_total = time.perf_counter()

    def step(stage, message):
        logger.info("case_analysis_stage", extra={"event_type": stage, "case_id": str(case_id), "stage": stage})
        progress(stage, message)

    t_prep = time.perf_counter()
    step('preparing_documents', 'Preparing private case documents')
    embed = _ensure_embed_model(embed)
    assert_case(user_id, case_id)
    if not list_documents(user_id, case_id):
        raise HTTPException(400, 'Upload at least one private case PDF first.')
    prep_ms = round((time.perf_counter() - t_prep) * 1000, 1)
    logger.info("documents_ready", extra={"event_type": "documents_ready", "case_id": str(case_id), "elapsed_ms": prep_ms})

    t_ret = time.perf_counter()
    step('retrieving_context', 'Selecting source-grounded case excerpts')
    context = _compact_context(user_id, case_id, embed, reranker, int(os.getenv('CASE_INTELLIGENCE_MAX_CHARS', '10000')))
    if not context:
        raise HTTPException(400, 'No extractable case text was found.')
    ret_ms = round((time.perf_counter() - t_ret) * 1000, 1)
    logger.info("retrieval_completed", extra={"event_type": "retrieval_completed", "case_id": str(case_id), "elapsed_ms": ret_ms})

    schema = '{"summary":"","parties":[{"name":"","role":"","source_file":"","page":null}],"important_facts":[{"fact":"","source_file":"","page":null}],"legal_issues":[{"issue":"","basis":"","source_file":"","page":null}],"timeline":[{"date":"","time":null,"event":"","source_file":"","page":null}],"evidence":[{"label":"","type":"testimonial|digital|documentary|forensic|physical|other","summary":"","supports":"prosecution|defence|neutral|unknown","source_file":"","page":null,"caveat":""}],"claims":[{"topic":"","claim":"","source_file":"","page":null}],"contradictions":[{"issue":"","statement_a":"","source_a":"","page_a":null,"statement_b":"","source_b":"","page_b":null,"severity":"low|medium|high","explanation":""}],"statutes":[{"provision":"","context":"","source_file":"","page":null}],"unresolved_questions":[]}'
    prompt = ("You are LEXAI Case Intelligence. Analyze ONLY supplied source-grounded excerpts. Do not invent facts, dates, parties, statutes, evidence or citations. If information is absent, use an empty array or add an unresolved question. Only mark a contradiction when supplied sources genuinely conflict. Keep values concise so the JSON completes within the output budget. Return ONE valid JSON object only. Do not use markdown fences or prose. Schema:\n" + schema + "\n\nCASE EXCERPTS:\n" + context)

    t_llm = time.perf_counter()
    step('generating_analysis', 'Generating structured Case Intelligence')
    logger.info("llm_started", extra={"event_type": "llm_started", "case_id": str(case_id)})
    result = route_task('case_intelligence', prompt, purpose='extract', groq_client=client, temperature=.1, max_tokens=int(os.getenv('TOKENS_CASE_INTELLIGENCE', '1400')))
    if not result.get('ok'):
        raise HTTPException(502, detail={'code': 'provider_unavailable', 'message': 'Case Intelligence providers are temporarily unavailable. Private Q&A and evidence verification remain available.', 'retryable': True})
    llm_ms = round((time.perf_counter() - t_llm) * 1000, 1)
    logger.info("llm_completed", extra={"event_type": "llm_completed", "case_id": str(case_id), "provider": result.get('provider'), "model": result.get('model'), "elapsed_ms": llm_ms})

    t_norm = time.perf_counter()
    step('normalizing', 'Validating and normalizing structured analysis')
    raw = result.get('text', '')
    warnings = []
    try:
        data, locally_repaired = _parse_structured(raw)
        data = _normalize_intelligence(data)
        if locally_repaired:
            warnings.append('Provider JSON required local structural repair.')
    except Exception:
        data, repair_meta = _structured_repair_fallback(raw, schema, client, result.get('provider'))
        if data is None:
            data = _normalize_intelligence({'summary': 'Advanced structured analysis could not be fully parsed. Private document Q&A and evidence verification remain available.'})
            warnings.append('Structured analysis was incomplete after local repair and alternate-provider repair. Empty sections were preserved safely.')
            repair_meta = repair_meta or {}
        else:
            warnings.append('Structured output was repaired by the alternate AI provider without adding new facts.')
        result = {**result, 'repair_provider': repair_meta.get('provider'), 'repair_model': repair_meta.get('model')}

    if data.get('summary') and len(data.get('summary', '')) >= 80 and _structured_children_empty(data):
        recovered, recovery_meta = _targeted_structure_fallback(context, client, result)
        if recovered:
            for key in ('timeline', 'evidence', 'contradictions', 'legal_issues'):
                if not data.get(key) and recovered.get(key):
                    data[key] = recovered[key]
            if any(recovered.get(k) for k in ('timeline', 'evidence', 'legal_issues')):
                warnings.append('Structured child sections were recovered with a targeted extraction pass.')
                result = {**result, 'structure_recovery_provider': recovery_meta.get('provider'), 'structure_recovery_model': recovery_meta.get('model')}
        if _structured_children_empty(data):
            warnings.append('Case summary was generated, but Timeline, Evidence and Legal Issues could not be reliably extracted. Re-analyze after checking source text quality.')
            data['_incomplete_structured_analysis'] = True

    # Strict Pydantic schema validation (ensures all arrays are lists, never None/undefined)
    validated = CanonicalIntelligenceSchema(**{k: data.get(k) for k in CanonicalIntelligenceSchema.model_fields}).model_dump()
    data.update(validated)

    completeness = _completeness(data)
    data['_completeness'] = completeness
    if completeness['status'] == 'incomplete':
        raise HTTPException(422, detail={'code': 'incomplete_case_intelligence', 'message': 'Case Intelligence could not extract a reliable summary plus Timeline, Evidence or Legal Issues from the uploaded documents. Check PDF text/OCR quality and retry.', 'retryable': True, 'completeness': completeness})
    if completeness['status'] == 'partial':
        warnings.append('Case Intelligence is partial: only one structured section was confidently extracted.')
        data['_incomplete_structured_analysis'] = True
    else:
        data['_incomplete_structured_analysis'] = False

    norm_ms = round((time.perf_counter() - t_norm) * 1000, 1)
    logger.info("normalization_completed", extra={"event_type": "normalization_completed", "case_id": str(case_id), "elapsed_ms": norm_ms})

    fp = _fingerprint(user_id, case_id)
    now = int(time.time())
    docs = list_documents(user_id, case_id)
    try:
        from bns_lens import extract_and_map_case_statutes
        data['statutory_transitions'] = extract_and_map_case_statutes(data, docs)
    except Exception:
        data['statutory_transitions'] = {'mappings': [], 'temporal_context': {}, 'detected_count': 0}

    data['_analysis_status'] = completeness['status']
    data['_analysis_version'] = ANALYSIS_VERSION
    data['_document_fingerprint'] = fp
    data['_updated_at'] = now

    t_save = time.perf_counter()
    step('saving', 'Saving completed Case Intelligence')
    total_ms = round((time.perf_counter() - t_total) * 1000, 1)
    timings = {
        'document_prep_ms': prep_ms,
        'retrieval_ms': ret_ms,
        'llm_ms': llm_ms,
        'normalization_ms': norm_ms,
        'total_ms': total_ms,
    }
    data['_generation'] = {
        'provider': result.get('provider'),
        'model': result.get('model'),
        'fallback_used': bool(result.get('fallback_used') or result.get('resilience_fallback')),
        'fallback_reason': result.get('fallback_reason'),
        'repair_provider': result.get('repair_provider'),
        'repair_model': result.get('repair_model'),
        'structure_recovery_provider': result.get('structure_recovery_provider'),
        'structure_recovery_model': result.get('structure_recovery_model'),
        'warnings': warnings,
        'timings': timings,
    }

    if sb.enabled():
        try:
            sb.cache_set(user_id, case_id, 'case_intelligence', fp, data)
        except Exception as exc:
            logger.error("Supabase persistence failed for case=%s: %s", case_id, exc)
            raise HTTPException(502, detail={'code': 'supabase_save_failed', 'message': 'Could not persist Case Intelligence to Supabase. Please retry.', 'retryable': True}) from exc
    else:
        with sqlite3.connect(DB_PATH) as db:
            db.execute('INSERT OR REPLACE INTO case_intelligence_cache(case_id,user_id,document_fingerprint,payload,updated_at) VALUES(?,?,?,?,?)', (case_id, user_id, fp, json.dumps(data, ensure_ascii=False), now))
            db.commit()

    # Record persistent version + structural diff
    version_meta = {}
    try:
        from evidence_gaps import analyze_evidence_gaps
        from intelligence_versioning import record_intelligence_version
        curr_gaps = analyze_evidence_gaps(data, docs)
        version_meta = record_intelligence_version(user_id, case_id, fp, data, curr_gaps=curr_gaps)
    except Exception as ver_exc:
        logger.warning("Intelligence version recording skipped: %s", ver_exc)

    save_ms = round((time.perf_counter() - t_save) * 1000, 1)
    timings['supabase_save_ms'] = save_ms
    timings['total_ms'] = round((time.perf_counter() - t_total) * 1000, 1)
    logger.info("supabase_saved", extra={"event_type": "supabase_saved", "case_id": str(case_id), "elapsed_ms": save_ms})

    step('completed', 'Case Intelligence completed')
    return {'status': 'ready', 'stale': False, 'partial': bool(warnings), 'warnings': warnings, 'updated_at': now, 'intelligence': data, 'timings': timings, 'version': version_meta}


def section(user_id,case_id,kind):
    c=get_intelligence(user_id,case_id)
    if c.get('status')!='ready' or not c.get('intelligence'):
        raise HTTPException(409,'Analyze or update the case first. This section uses saved Case Intelligence and makes no additional AI call.')
    if kind not in {'timeline','evidence','contradictions'}:raise HTTPException(400,'Unknown analysis type.')
    return {'items':c['intelligence'].get(kind,[]),'cached':True}


def brief(user_id,case_id):
    c=get_intelligence(user_id,case_id)
    if c.get('status')!='ready' or not c.get('intelligence'):
        raise HTTPException(409,'Analyze or update the case first. Case Brief is rendered from saved intelligence without another AI call.')
    x=c['intelligence']
    return {'case_summary':x.get('summary',''),'parties':x.get('parties',[]),'material_facts':x.get('important_facts',[]),'legal_issues':x.get('legal_issues',[]),'timeline':x.get('timeline',[]),'statutes':x.get('statutes',[]),'key_evidence':x.get('evidence',[]),'contradictions':x.get('contradictions',[]),'unresolved_questions':x.get('unresolved_questions',[]),'generated_from_cache':True}



# ─── Specialized Feature Endpoints (Derived from Canonical Case Intelligence) ─

def get_or_build_evidence_graph(user_id: int, case_id: str, client=None):
    """Derives the Legal Evidence & Claim Graph from canonical Case Intelligence (zero extra LLM calls)."""
    assert_case(user_id, case_id)
    intel_res = get_intelligence(user_id, case_id)
    intel = intel_res.get("intelligence")
    if intel:
        from legal_evidence_graph import build_evidence_graph_from_intelligence
        graph = build_evidence_graph_from_intelligence(intel)
        from trust_pipeline import get_case_trust_index
        trust_idx = get_case_trust_index(user_id, case_id)
        for node in graph.get("nodes") or []:
            if str(node.get("type") or "").lower() == "evidence":
                sf = str(node.get("source_file") or node.get("label") or "").lower()
                did = str(node.get("document_id") or "")
                t = trust_idx.get(did) or trust_idx.get(sf)
                if t:
                    node["evidence_trust"] = {
                        "overall_review_status": t.get("overall_review_status"),
                        "integrity_status": t.get("integrity_status"),
                        "provenance_status": t.get("provenance_status"),
                        "spectral_synthetic_signal": t.get("spectral_synthetic_signal"),
                        "corroboration_status": t.get("corroboration_status"),
                    }
        return {
            **graph,
            "intelligence_status": intel_res.get("status", "ready"),
            "stale": bool(intel_res.get("stale")),
        }

    return {
        "nodes": [],
        "edges": [],
        "intelligence_status": intel_res.get("status", "missing"),
        "stale": True,
        "summary": {
            "total_nodes": 0,
            "total_edges": 0,
            "message": "Run Case Intelligence analysis to build the Evidence Graph.",
        },
    }


def get_or_build_timeline(user_id: int, case_id: str, client=None):
    """Derives the Chronological Case Timeline from canonical Case Intelligence (zero extra LLM calls)."""
    assert_case(user_id, case_id)
    intel_res = get_intelligence(user_id, case_id)
    intel = intel_res.get("intelligence")
    if intel:
        from case_timeline import build_timeline_from_intelligence
        tl = build_timeline_from_intelligence(intel)
        return {
            **tl,
            "intelligence_status": intel_res.get("status", "ready"),
            "stale": bool(intel_res.get("stale")),
        }

    return {
        "events": [],
        "conflict_count": 0,
        "intelligence_status": intel_res.get("status", "missing"),
        "stale": True,
        "message": "Run Case Intelligence analysis to extract the chronological timeline.",
    }


def get_or_build_contradictions(user_id: int, case_id: str, client=None):
    """Derives Cross-Document Contradictions from canonical Case Intelligence (zero extra LLM calls)."""
    assert_case(user_id, case_id)
    intel_res = get_intelligence(user_id, case_id)
    intel = intel_res.get("intelligence")
    if intel:
        raw_items = intel.get("contradictions") or []
        contradictions = []
        for idx, c in enumerate(raw_items):
            if not isinstance(c, dict):
                continue
            sev = str(c.get("severity") or "medium").lower()
            status = "confirmed" if sev == "high" else "possible"
            contradictions.append({
                "id": f"contra_{idx + 1}",
                "category": "factual_claims",
                "status": status,
                "severity": sev,
                "topic": c.get("issue") or "Factual Discrepancy",
                "explanation": c.get("explanation") or c.get("issue") or "",
                "claim_a": {
                    "text": c.get("statement_a") or "",
                    "source_document": c.get("source_a") or "Case Record",
                    "page": c.get("page_a") or 1,
                },
                "claim_b": {
                    "text": c.get("statement_b") or "",
                    "source_document": c.get("source_b") or "Case Record",
                    "page": c.get("page_b") or 1,
                },
            })
        confirmed = sum(1 for x in contradictions if x["status"] == "confirmed")
        possible = len(contradictions) - confirmed
        return {
            "contradictions": contradictions,
            "summary": {
                "total": len(contradictions),
                "confirmed": confirmed,
                "possible": possible,
                "note": "Derived from canonical Case Intelligence." if contradictions else "No irreconcilable factual conflicts found in the analyzed case documents.",
            },
            "intelligence_status": intel_res.get("status", "ready"),
            "stale": bool(intel_res.get("stale")),
        }

    return {
        "contradictions": [],
        "summary": {
            "total": 0,
            "confirmed": 0,
            "possible": 0,
            "message": "Run Case Intelligence analysis to detect cross-document contradictions.",
        },
        "intelligence_status": intel_res.get("status", "missing"),
        "stale": True,
    }


def get_or_build_evidence_gaps(user_id: int, case_id: str):
    """Derive Evidence Gaps deterministically from canonical Case Intelligence (zero LLM calls)."""
    assert_case(user_id, case_id)
    intel_res = get_intelligence(user_id, case_id)
    intel = intel_res.get("intelligence")
    if intel:
        from evidence_gaps import analyze_evidence_gaps
        docs = list_documents(user_id, case_id)
        gaps = analyze_evidence_gaps(intel, docs)
        return {
            **gaps,
            "intelligence_status": intel_res.get("status", "ready"),
            "stale": bool(intel_res.get("stale")),
        }
    return {
        "gaps": [],
        "summary": {"total": 0, "high": 0, "medium": 0, "low": 0},
        "intelligence_status": intel_res.get("status", "missing"),
        "stale": True,
    }


def get_or_build_evidence_matrix(user_id: int, case_id: str):
    """Derive Evidence Matrix deterministically from canonical Case Intelligence (zero LLM calls)."""
    assert_case(user_id, case_id)
    intel_res = get_intelligence(user_id, case_id)
    intel = intel_res.get("intelligence")
    if intel:
        from evidence_matrix import build_evidence_matrix
        docs = list_documents(user_id, case_id)
        gaps_res = get_or_build_evidence_gaps(user_id, case_id)
        tl_res = get_or_build_timeline(user_id, case_id)
        graph_res = get_or_build_evidence_graph(user_id, case_id)
        matrix = build_evidence_matrix(intel, gaps_res, tl_res, graph_res, docs)
        from trust_pipeline import get_case_trust_index
        trust_idx = get_case_trust_index(user_id, case_id)
        for row in matrix.get("rows") or []:
            row_trusts = []
            for src in row.get("sources") or []:
                did = str(src.get("document_id") or "")
                dname = str(src.get("document_name") or "").lower()
                t = trust_idx.get(did) or trust_idx.get(dname)
                if t:
                    src["evidence_trust"] = t
                    row_trusts.append(t.get("overall_review_status", "NOT_ANALYZED"))
            row["evidence_trust_summary"] = row_trusts[0] if row_trusts else "NOT_ANALYZED"
        return {
            **matrix,
            "intelligence_status": intel_res.get("status", "ready"),
            "stale": bool(intel_res.get("stale")),
        }
    return {
        "rows": [],
        "summary": {
            "total_claims": 0,
            "contradicted": 0,
            "unsupported": 0,
            "single_source": 0,
            "high_confidence": 0,
            "low_confidence": 0,
        },
        "intelligence_status": intel_res.get("status", "missing"),
        "stale": True,
    }


def get_or_build_review_matrix(user_id: int, case_id: str, custom_parameters: Optional[List[str]] = None):
    """Build Multi-Document Review Matrix across uploaded case documents."""
    assert_case(user_id, case_id)
    docs = list_documents(user_id, case_id)
    intel_res = get_intelligence(user_id, case_id)
    intel = intel_res.get("intelligence") or {}
    chunks_by_doc: Dict[str, List[Dict[str, Any]]] = {}
    for d in docs:
        doc_id = str(d.get("id") or "")
        doc_name = str(d.get("name") or "")
        try:
            from supabase_db import get_chunks_for_document
            ch = get_chunks_for_document(case_id, doc_id) or []
        except Exception:
            ch = []
        chunks_by_doc[doc_id or doc_name] = ch
    from review_matrix import build_review_matrix
    matrix = build_review_matrix(docs, chunks_by_doc=chunks_by_doc, intelligence=intel, custom_parameters=custom_parameters)
    return {
        **matrix,
        "intelligence_status": intel_res.get("status", "ready"),
        "stale": bool(intel_res.get("stale")),
    }


def get_or_build_transitions(user_id: int, case_id: str):
    """Derive statutory transitions (IPC/CrPC/IEA -> BNS/BNSS/BSA) from canonical Case Intelligence."""
    assert_case(user_id, case_id)
    intel_res = get_intelligence(user_id, case_id)
    intel = intel_res.get("intelligence")
    if intel:
        if intel.get("statutory_transitions"):
            return {
                **intel["statutory_transitions"],
                "intelligence_status": intel_res.get("status", "ready"),
                "stale": bool(intel_res.get("stale")),
            }
        from bns_lens import extract_and_map_case_statutes
        docs = list_documents(user_id, case_id)
        tr = extract_and_map_case_statutes(intel, docs)
        return {
            **tr,
            "intelligence_status": intel_res.get("status", "ready"),
            "stale": bool(intel_res.get("stale")),
        }
    return {
        "mappings": [],
        "temporal_context": {"status": "UNKNOWN_TEMPORAL_CONTEXT", "label": "Not Analyzed"},
        "detected_count": 0,
        "intelligence_status": intel_res.get("status", "missing"),
        "stale": True,
    }
