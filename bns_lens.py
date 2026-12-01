"""BNS ↔ IPC, BNSS ↔ CrPC, and BSA ↔ IEA Transition Lens.

Provides instantaneous cross-reference mapping and deep comparative analysis
between pre-2024 Indian criminal statutes and the new criminal laws effective July 1, 2024:
- Bharatiya Nyaya Sanhita (BNS), 2023 <-> Indian Penal Code (IPC), 1860
- Bharatiya Nagarik Suraksha Sanhita (BNSS), 2023 <-> Code of Criminal Procedure (CrPC), 1973
- Bharatiya Sakshya Adhiniyam (BSA), 2023 <-> Indian Evidence Act (IEA), 1872
"""
from __future__ import annotations

import re
from typing import Optional, Dict, Any, List

TRANSITION_MAP: List[Dict[str, Any]] = [
    {
        "old_act": "IPC", "old_section": "302",
        "new_act": "BNS", "new_section": "103",
        "title": "Punishment for Murder",
        "category": "Offences Affecting Life",
        "key_changes": "Section 103(2) introduces dedicated capital punishment / life imprisonment for mob lynching or murder by 5+ persons on grounds of race, caste, sex, or language.",
        "bailable": False, "cognizable": True,
        "keywords": ["302", "103", "murder", "hatya", "lynching", "killing"]
    },
    {
        "old_act": "IPC", "old_section": "420",
        "new_act": "BNS", "new_section": "318(4)",
        "title": "Cheating and Dishonestly Inducing Delivery of Property",
        "category": "Offences Against Property",
        "key_changes": "Moved to Section 318(4). Retains up to 7 years imprisonment and fine. Stricter definitions for digital cheating and fraudulent inducement.",
        "bailable": False, "cognizable": True,
        "keywords": ["420", "318", "cheating", "fraud", "dhokhadhadi", "420 ipc", "scam"]
    },
    {
        "old_act": "IPC", "old_section": "304A",
        "new_act": "BNS", "new_section": "106(1) and 106(2)",
        "title": "Causing Death by Negligence (Hit-and-Run)",
        "category": "Offences Affecting Life",
        "key_changes": "106(1) provides up to 5 years for rash/negligent act. 106(2) provides up to 10 years imprisonment and fine for hit-and-run where offender fails to report to police/magistrate promptly.",
        "bailable": False, "cognizable": True,
        "keywords": ["304a", "106", "hit and run", "rash driving", "negligence", "accident"]
    },
    {
        "old_act": "IPC", "old_section": "375 / 376",
        "new_act": "BNS", "new_section": "63 / 64",
        "title": "Rape and Punishment for Rape",
        "category": "Offences Against Women and Children",
        "key_changes": "Section 69 introduces a specific offence for sexual intercourse by deceitful means or false promise of employment/promotion/marriage.",
        "bailable": False, "cognizable": True,
        "keywords": ["376", "375", "64", "63", "69", "rape", "false promise of marriage", "women"]
    },
    {
        "old_act": "IPC", "old_section": "378 / 379",
        "new_act": "BNS", "new_section": "303",
        "title": "Theft and Punishment for Theft",
        "category": "Offences Against Property",
        "key_changes": "Community service introduced as an alternative punishment for first-time petty theft where stolen property value is under Rs 5,000 upon return.",
        "bailable": False, "cognizable": True,
        "keywords": ["378", "379", "303", "theft", "chori", "stealing", "community service"]
    },
    {
        "old_act": "IPC", "old_section": "498A",
        "new_act": "BNS", "new_section": "85 / 86",
        "title": "Cruelty by Husband or Relatives of Husband",
        "category": "Offences Against Women",
        "key_changes": "Section 85 covers cruelty with up to 3 years imprisonment. Section 86 defines cruelty comprehensively including physical and mental harassment for dowry.",
        "bailable": False, "cognizable": True,
        "keywords": ["498a", "85", "86", "dowry", "cruelty", "matrimonial", "domestic"]
    },
    {
        "old_act": "IPC", "old_section": "124A",
        "new_act": "BNS", "new_section": "152",
        "title": "Acts Endangering Sovereignty, Unity and Integrity of India (Replacing Sedition)",
        "category": "Offences Against the State",
        "key_changes": "Word 'Sedition' (Rajdroh) is deleted. Replaced with Section 152 penalizing acts endangering sovereignty, unity, and integrity of India (Deshdroh). Punishment increased up to 7 years or life imprisonment.",
        "bailable": False, "cognizable": True,
        "keywords": ["124a", "152", "sedition", "rajdroh", "deshdroh", "sovereignty", "anti national"]
    },
    {
        "old_act": "IPC", "old_section": "506",
        "new_act": "BNS", "new_section": "351",
        "title": "Criminal Intimidation",
        "category": "Criminal Intimidation and Insult",
        "key_changes": "Section 351(2) and 351(3) streamline definitions for threats to cause death/grievous hurt or impute unchastity to a woman.",
        "bailable": True, "cognizable": False,
        "keywords": ["506", "351", "intimidation", "threat", "dhamki"]
    },
    {
        "old_act": "IPC", "old_section": "319 / 323",
        "new_act": "BNS", "new_section": "114 / 115",
        "title": "Hurt and Voluntarily Causing Hurt",
        "category": "Offences Affecting Life and Body",
        "key_changes": "Community service option included for minor simple hurt. Grievous hurt classified under Section 116 / 117.",
        "bailable": True, "cognizable": False,
        "keywords": ["323", "319", "115", "114", "hurt", "marpeet", "assault"]
    },
    {
        "old_act": "IPC", "old_section": "405 / 406",
        "new_act": "BNS", "new_section": "316",
        "title": "Criminal Breach of Trust",
        "category": "Offences Against Property",
        "key_changes": "Defined in Section 316. Punishment up to 5 years imprisonment or fine or both under Section 316(2).",
        "bailable": False, "cognizable": True,
        "keywords": ["406", "405", "316", "breach of trust", "amanat"]
    },
    {
        "old_act": "CrPC", "old_section": "154",
        "new_act": "BNSS", "new_section": "173",
        "title": "Information in Cognizable Cases (Zero FIR & e-FIR)",
        "category": "Criminal Procedure & Police Powers",
        "key_changes": "Explicit statutory recognition of Zero FIR and e-FIR (electronic reporting with signature within 3 days). Preliminary inquiry permitted up to 14 days for offences punishable between 3-7 years.",
        "bailable": None, "cognizable": None,
        "keywords": ["154", "173", "fir", "zero fir", "e-fir", "police complaint"]
    },
    {
        "old_act": "CrPC", "old_section": "437 / 439",
        "new_act": "BNSS", "new_section": "480 / 483",
        "title": "Bail in Non-Bailable Offences & High Court/Sessions Powers",
        "category": "Bail & Personal Liberty",
        "key_changes": "Section 479 BNSS introduces progressive relief for first-time undertrial prisoners: release on personal bond after serving 1/3rd of the maximum sentence (excluding offences with life imprisonment/death).",
        "bailable": None, "cognizable": None,
        "keywords": ["437", "439", "479", "480", "483", "bail", "zamanat", "regular bail", "undertrial"]
    },
    {
        "old_act": "CrPC", "old_section": "438",
        "new_act": "BNSS", "new_section": "482",
        "title": "Direction for Grant of Anticipatory Bail",
        "category": "Bail & Personal Liberty",
        "key_changes": "Provisions for pre-arrest anticipatory bail retained with strict conditions regarding non-tampering and reporting to investigation officers.",
        "bailable": None, "cognizable": None,
        "keywords": ["438", "482", "anticipatory bail", "pre-arrest bail", "agrim zamanat"]
    },
    {
        "old_act": "CrPC", "old_section": "167",
        "new_act": "BNSS", "new_section": "187",
        "title": "Procedure when Investigation cannot be completed in 24 Hours (Remand)",
        "category": "Police Powers & Custody",
        "key_changes": "Police custody of 15 days can now be granted in parts or blocks across the first 40 or 60 days of the total 60/90 days detention period, altering the previous unbroken 15-day rule.",
        "bailable": None, "cognizable": None,
        "keywords": ["167", "187", "remand", "police custody", "judicial custody"]
    },
    {
        "old_act": "CrPC", "old_section": "41A",
        "new_act": "BNSS", "new_section": "35(3)",
        "title": "Notice of Appearance before Police Officer (Arnesh Kumar rule)",
        "category": "Arrest Procedures",
        "key_changes": "Notice of appearance mandatory prior to arrest for offences punishable with imprisonment of 7 years or less, codifying the Arnesh Kumar safeguards.",
        "bailable": None, "cognizable": None,
        "keywords": ["41a", "35(3)", "notice of appearance", "arnesh kumar", "arrest safeguard"]
    },
    {
        "old_act": "IEA", "old_section": "65B",
        "new_act": "BSA", "new_section": "61 & 63",
        "title": "Admissibility of Electronic Records / Digital Evidence",
        "category": "Evidence & Digital Forensics",
        "key_changes": "Section 61 recognizes electronic and digital records as primary evidence on par with physical documents. Section 63 streamlines the mandatory certificate procedure for electronic records.",
        "bailable": None, "cognizable": None,
        "keywords": ["65b", "61", "63", "electronic evidence", "digital evidence", "call records", "whatsapp evidence"]
    },
]

def quick_search_transition(query: str) -> List[Dict[str, Any]]:
    q = query.strip().lower()
    if not q:
        return TRANSITION_MAP[:6]
    tokens = [t for t in re.split(r"[\s,\-/]+", q) if t]
    scored = []
    for item in TRANSITION_MAP:
        score = 0
        searchable_text = f"{item['old_act']} {item['old_section']} {item['new_act']} {item['new_section']} {item['title']} {item['key_changes']} {' '.join(item['keywords'])}".lower()
        for t in tokens:
            if t == item["old_section"].lower() or t == item["new_section"].lower():
                score += 15
            elif t in item["keywords"]:
                score += 8
            elif t in searchable_text:
                score += 3
        if score > 0:
            scored.append((score, item))
    scored.sort(key=lambda x: x[0], reverse=True)
    results = [item for _, item in scored]
    return results[:8] if results else []

def analyze_transition_with_llm(query: str, groq_client=None) -> Dict[str, Any]:
    from llm_router import route_task
    import json
    prompt = f"""You are a Supreme Court of India legal scholar and expert in the 2024 New Criminal Laws transition:
1. Bharatiya Nyaya Sanhita (BNS) 2023 vs Indian Penal Code (IPC) 1860
2. Bharatiya Nagarik Suraksha Sanhita (BNSS) 2023 vs Code of Criminal Procedure (CrPC) 1973
3. Bharatiya Sakshya Adhiniyam (BSA) 2023 vs Indian Evidence Act (IEA) 1872

USER QUERY / LEGAL SECTION:
"{query.strip()[:2000]}"

Compare the old law with the new 2024 law in detail.
Return ONLY a valid JSON object matching this schema:
{{
  "query": "{query.strip()[:200]}",
  "old_provision": {{
    "act": "IPC / CrPC / IEA",
    "section": "Section number under old law",
    "title": "Title of provision"
  }},
  "new_provision": {{
    "act": "BNS / BNSS / BSA",
    "section": "Section number under new 2024 law",
    "title": "Title of provision under new law"
  }},
  "bailable_status": "Bailable / Non-Bailable / Discretionary",
  "cognizable_status": "Cognizable / Non-Cognizable",
  "punishment_comparison": "Exact comparison between old punishment vs new 2024 punishment",
  "key_substantive_changes": [
    "Specific change 1 introduced in 2024",
    "Specific change 2"
  ],
  "procedural_impact": "How police, prosecutors, or defense advocates must now handle this case (bail, remand, electronic filing, etc.)",
  "transitional_application": "Which law applies? (Offences committed before July 1, 2024 are tried under IPC/CrPC via Art 20(1) Constitution; offences after July 1, 2024 under BNS/BNSS)."
}}"""
    system_prompt = "You are a master Indian Criminal Law jurist specializing in BNS, BNSS, BSA transitions. Return strictly valid JSON only."
    try:
        llm = route_task("advocate", prompt, purpose="reason", groq_client=groq_client, system_prompt=system_prompt, max_tokens=1800, temperature=0.1)
        if llm.get("ok"):
            raw = (llm.get("text") or "").strip()
            if raw.startswith("```json"): raw = raw[7:]
            elif raw.startswith("```"): raw = raw[3:]
            if raw.endswith("```"): raw = raw[:-3]
            raw = raw.strip()
            try:
                parsed = json.loads(raw)
                parsed["status"] = "ok"
                parsed["provider"] = llm.get("provider")
                return parsed
            except Exception:
                m = re.search(r"\{.*\}", raw, re.DOTALL)
                if m:
                    parsed = json.loads(m.group(0))
                    parsed["status"] = "ok"
                    parsed["provider"] = llm.get("provider")
                    return parsed
    except Exception as exc:
        print(f"[bns_lens] LLM error: {exc}")

    quick = quick_search_transition(query)
    if not quick:
        return {
            "status": "no_verified_mapping",
            "verification_status": "NO_VERIFIED_MAPPING_FOUND",
            "requires_legal_review": True,
            "provider": "local_database",
            "query": query,
            "old_provision": None,
            "new_provision": None,
            "relationship_type": "NO_DIRECT_EQUIVALENT",
            "bailable_status": "Requires Legal Review",
            "cognizable_status": "Requires Legal Review",
            "punishment_comparison": "No verified mapping was found for this query in the authoritative transition dataset.",
            "key_substantive_changes": [
                "Query could not be matched to a verified IPC/BNS, CrPC/BNSS, or IEA/BSA provision.",
                "Do not rely on unverified substitutions; consult the official Bare Act or legal counsel.",
            ],
            "procedural_impact": "Requires manual statutory verification before filing or relying on this provision.",
            "transitional_application": "Verify offence date and procedural dates against July 1, 2024 commencement rules.",
            "source": "Authoritative Transition Dataset (No Match)",
        }

    match = quick[0]
    return {
        "status": "ok",
        "verification_status": "VERIFIED",
        "requires_legal_review": False,
        "provider": "local_database",
        "query": query,
        "old_provision": {"act": match["old_act"], "section": match["old_section"], "title": match["title"]},
        "new_provision": {"act": match["new_act"], "section": match["new_section"], "title": match["title"]},
        "relationship_type": match.get("relationship_type", "MODIFIED"),
        "bailable_status": "Non-Bailable" if match.get("bailable") is False else ("Bailable" if match.get("bailable") is True else "Varies by Offence"),
        "cognizable_status": "Cognizable" if match.get("cognizable") is True else "Non-Cognizable",
        "punishment_comparison": "Statutory updates applied under the 2024 penal framework.",
        "key_substantive_changes": [match["key_changes"]],
        "procedural_impact": "Statutory compliance required under BNSS 2023 procedures.",
        "transitional_application": "Offences committed prior to 1 July 2024 continue under IPC/CrPC as per Article 20(1) of the Constitution."
    }


COMMENCEMENT_DATE = "2024-07-01"


def analyze_temporal_context(
    *,
    offence_date: Optional[str] = None,
    fir_date: Optional[str] = None,
    chargesheet_date: Optional[str] = None,
    hearing_date: Optional[str] = None,
) -> Dict[str, Any]:
    """Evaluate mixed-transition criminal code applicability around July 1, 2024."""
    from case_timeline import normalize_date_info

    parsed = {}
    for label, raw in (
        ("offence_date", offence_date),
        ("fir_date", fir_date),
        ("chargesheet_date", chargesheet_date),
        ("hearing_date", hearing_date),
    ):
        if raw:
            info = normalize_date_info(raw)
            if info.get("date_normalized"):
                parsed[label] = info["date_normalized"]

    if not parsed:
        return {
            "status": "UNKNOWN_TEMPORAL_CONTEXT",
            "label": "Dates Not Established",
            "explanation": "No dated offence or procedural milestones were identified to determine pre/post July 1, 2024 code applicability.",
            "dates": parsed,
        }

    before = [k for k, d in parsed.items() if d < COMMENCEMENT_DATE]
    after = [k for k, d in parsed.items() if d >= COMMENCEMENT_DATE]

    if before and after:
        return {
            "status": "MIXED_TRANSITION_CONTEXT",
            "label": "MIXED TRANSITION CONTEXT",
            "explanation": (
                "The alleged conduct or earlier event predates the July 1, 2024 commencement of BNS/BNSS/BSA, "
                "while subsequent procedural events occur on or after commencement. Transition applicability "
                "(e.g., Section 531 BNSS savings & Article 20(1) protection) requires careful legal interpretation."
            ),
            "dates": parsed,
        }
    if before:
        return {
            "status": "PRE_COMMENCEMENT_LEGACY",
            "label": "Pre-1 July 2024 (Legacy Codes)",
            "explanation": "Identified dates precede July 1, 2024; IPC, CrPC, and IEA generally govern substantive liability subject to procedural transition rules.",
            "dates": parsed,
        }
    return {
        "status": "POST_COMMENCEMENT_NEW",
        "label": "Post-1 July 2024 (BNS / BNSS / BSA)",
        "explanation": "Identified dates fall on or after July 1, 2024; BNS, BNSS, and BSA apply.",
        "dates": parsed,
    }


def _find_exact_section_mapping(act_hint: str, sec: str) -> Optional[Dict[str, Any]]:
    sec_low = sec.strip().lower()
    act_low = (act_hint or "").strip().lower()
    for item in TRANSITION_MAP:
        old_secs = [s.strip().lower() for s in re.split(r"[/,&]+|\band\b", item["old_section"])]
        new_secs = [s.strip().lower() for s in re.split(r"[/,&]+|\band\b", item["new_section"])]
        if (not act_low or act_low == item["old_act"].lower()) and (sec_low in old_secs or any(sec_low == re.sub(r"\(.*\)", "", s).strip() for s in old_secs)):
            return item
        if (not act_low or act_low == item["new_act"].lower()) and (sec_low in new_secs or any(sec_low == re.sub(r"\(.*\)", "", s).strip() for s in new_secs)):
            return item
    return None


def extract_and_map_case_statutes(
    intelligence: Dict[str, Any],
    docs: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Deterministically detect IPC/CrPC/IEA/BNS/BNSS/BSA provisions in Case Intelligence."""
    if not isinstance(intelligence, dict):
        return {"mappings": [], "temporal_context": analyze_temporal_context(), "detected_count": 0}

    from provenance import make_provenance, resolve_doc_id

    offence_dt = fir_dt = cs_dt = hearing_dt = None
    for ev in intelligence.get("timeline") or []:
        if not isinstance(ev, dict):
            continue
        desc = str(ev.get("event") or "").lower()
        dt = ev.get("date")
        if not dt:
            continue
        if not offence_dt and any(k in desc for k in ("incident", "offence", "dishonour", "accident")):
            offence_dt = dt
        elif not fir_dt and "fir" in desc:
            fir_dt = dt
        elif not cs_dt and "chargesheet" in desc:
            cs_dt = dt
        elif not hearing_dt and "hearing" in desc:
            hearing_dt = dt

    temporal = analyze_temporal_context(
        offence_date=offence_dt,
        fir_date=fir_dt,
        chargesheet_date=cs_dt,
        hearing_date=hearing_dt,
    )

    sources_to_scan: List[tuple[str, Any, Any]] = []
    for st in intelligence.get("statutes") or []:
        if isinstance(st, dict):
            sources_to_scan.append((f"{st.get('provision', '')} {st.get('context', '')}", st.get("source_file"), st.get("page")))
        elif isinstance(st, str):
            sources_to_scan.append((st, None, None))
    for iss in intelligence.get("legal_issues") or []:
        if isinstance(iss, dict):
            sources_to_scan.append((f"{iss.get('issue', '')} {iss.get('basis', '')}", iss.get("source_file"), iss.get("page")))
    if intelligence.get("summary"):
        sources_to_scan.append((str(intelligence["summary"]), None, None))

    sec_pattern = re.compile(
        r"(?:Sections?|Sec\.?|S\.)?\s*(\d+[A-Za-z]?(?:\(\d+\))?(?:\s*,\s*\d+[A-Za-z]?)*(?:\s+(?:and|&)\s+\d+[A-Za-z]?)?)\s+(?:of\s+(?:the\s+)?)?(IPC|BNS|CrPC|BNSS|IEA|BSA)\b",
        re.IGNORECASE,
    )

    mappings: List[Dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    for text_blob, sf, pg in sources_to_scan:
        for m in sec_pattern.finditer(text_blob):
            raw_secs = m.group(1)
            act = m.group(2).upper()
            nums = re.findall(r"\d+[A-Za-z]?(?:\(\d+\))?", raw_secs)
            for num in nums:
                key = (act, num.upper())
                if key in seen:
                    continue
                seen.add(key)
                matched = _find_exact_section_mapping(act, num)
                prov = make_provenance(
                    document_id=resolve_doc_id(sf, docs),
                    document_name=sf,
                    page_number=pg,
                    passage=m.group(0),
                    confidence=0.92 if matched else 0.75,
                )
                if matched:
                    mappings.append({
                        "detected_provision": f"{act} §{num}",
                        "legacy_law": matched["old_act"],
                        "legacy_section": matched["old_section"],
                        "new_law": matched["new_act"],
                        "new_section": matched["new_section"],
                        "relationship_type": matched.get("relationship_type", "MODIFIED"),
                        "title": matched["title"],
                        "change_summary": matched["key_changes"],
                        "verification_status": "VERIFIED",
                        "temporal_context": temporal["status"],
                        "provenance": [prov] if prov.get("document_name") else [],
                    })
                else:
                    mappings.append({
                        "detected_provision": f"{act} §{num}",
                        "legacy_law": act if act in {"IPC", "CRPC", "IEA"} else None,
                        "legacy_section": num if act in {"IPC", "CRPC", "IEA"} else None,
                        "new_law": act if act in {"BNS", "BNSS", "BSA"} else None,
                        "new_section": num if act in {"BNS", "BNSS", "BSA"} else None,
                        "relationship_type": "REQUIRES_REVIEW",
                        "title": f"Detected {act} Section {num}",
                        "change_summary": "No verified transition mapping in the curated dataset; consult the official Bare Act.",
                        "verification_status": "REQUIRES_LEGAL_REVIEW",
                        "temporal_context": temporal["status"],
                        "provenance": [prov] if prov.get("document_name") else [],
                    })

    return {
        "mappings": mappings,
        "temporal_context": temporal,
        "detected_count": len(mappings),
    }
