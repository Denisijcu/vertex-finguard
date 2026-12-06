import hashlib
import json
import random
import re
from collections import Counter
from pathlib import Path
import duckdb
import requests

CFPB_API_URL = "https://www.consumerfinance.gov/data-research/consumer-complaints/search/api/v1/"

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
DB_PATH = DATA_DIR / "vertex_finguard.duckdb"
SFT_PATH = DATA_DIR / "vertex_finguard_sft.jsonl"

SYSTEM_INSTRUCTION = (
    "Eres Vertex-FinGuard, un agente de cumplimiento regulatorio financiero y gestión de riesgos (FinTech/Banking Compliance). "
    "Analiza la queja del consumidor del CFPB y devuelve ÚNICAMENTE un objeto JSON válido con el puntaje de riesgo, "
    "el marco regulatorio federal aplicable, alerta de escalamiento y un protocolo táctico de 3 pasos para remediación. "
    "No agregues texto fuera del JSON."
)


def sanitize_text(text: str | None, max_len: int = 1100) -> str:
    """Hardening OWASP LLM01: limpia caracteres de control y neutraliza delimitadores de inyección."""
    if not text:
        return "N/A"
    cleaned = re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", str(text))
    cleaned = re.sub(r"(?i)(ignore previous instructions|system:|assistant:|<\|.*?\|>)", "[REDACTED]", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:max_len]


def compute_hash(rec: dict) -> str:
    payload = (
        f"{rec['complaint_id']}|{rec['company']}|{rec['product']}|"
        f"{rec['issue']}|{rec['date_received']}|{rec['timely']}"
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def map_regulation_and_risk(rec: dict) -> tuple[str, int, bool]:
    prod = rec["product"].lower()
    issue = rec["issue"].lower()
    narr = rec["narrative"].lower()
    untimely = rec["timely"].lower() == "no"

    if "credit reporting" in prod or "credit report" in issue or "incorrect information" in issue:
        reg = "FCRA (Fair Credit Reporting Act)"
        score = 84
    elif "debt collection" in prod or "debt" in issue:
        reg = "FDCPA (Fair Debt Collection Practices Act)"
        score = 86
    elif "checking or savings" in prod or "money transfer" in prod or "virtual currency" in prod or "unauthorized" in narr:
        reg = "EFTA / Reg E (Electronic Fund Transfer Act)"
        score = 88
    elif "mortgage" in prod or "loan" in prod or "foreclosure" in issue:
        reg = "TILA / RESPA (Truth in Lending & Real Estate)"
        score = 85
    else:
        reg = "UDAAP / CFPB Consumer Protection"
        score = 78

    if untimely:
        score += 10
    if any(k in narr for k in ("fraud", "identity theft", "unauthorized", "scam", "locked", "frozen", "attorney")):
        score += 5

    score = min(99, score)
    escalate = score >= 88 or untimely
    return reg, score, escalate


def build_deterministic_triage(rec: dict) -> dict:
    reg, score, escalate = map_regulation_and_risk(rec)
    summary = f"{rec['issue']} ({rec['sub_issue']}) en {rec['product']}. Estado de respuesta oportuna: {rec['timely']}."

    protocol = [
        f"Auditar el expediente {rec['complaint_id']} bajo los requisitos de {reg} y verificar evidencia documental del cliente.",
        f"Emitir respuesta formal auditada dentro de la ventana regulatoria de 15 días del CFPB para {rec['company']}.",
    ]
    if escalate:
        protocol.append(
            "ESCALAMIENTO COMPLIANCE: Remitir al oficial de cumplimiento (CCO) y revisar controles internos para prevenir sanción o patrón sistémico."
        )
    else:
        protocol.append(
            "Registrar causa raíz en la matriz de riesgo operacional y validar cierre conforme con el consumidor."
        )

    return {
        "complaint_id": rec["complaint_id"],
        "company": rec["company"],
        "product": rec["product"],
        "issue": rec["issue"],
        "risk_score": score,
        "regulatory_framework": reg,
        "escalation_required": escalate,
        "state": rec["state"],
        "timely_response": rec["timely"],
        "compliance_summary": summary,
        "remediation_protocol": protocol,
    }


def fetch_cfpb_complaints(target_unique: int = 1000) -> list[dict]:
    headers = {"User-Agent": "Vertex-FinGuard/1.0 (Compliance Research)"}
    slices = [
        ("Respuestas fuera de tiempo (Timely=No)", {"timely": "No", "size": 250}),
        ("FCRA / Credit Reporting", {"search_term": "credit report", "size": 250}),
        ("FDCPA / Debt Collection", {"search_term": "debt collection", "size": 250}),
        ("EFTA / Unauthorized Transfers", {"search_term": "unauthorized", "size": 250}),
        ("TILA-RESPA / Mortgage & Loans", {"search_term": "mortgage", "size": 250}),
        ("UDAAP / Credit Cards & Fees", {"search_term": "credit card", "size": 250}),
    ]

    unique_by_id: dict[str, dict] = {}

    for label, extra_params in slices:
        params = {
            "sort": "created_date_desc",
            "has_narrative": "true",
            "no_aggs": "true",
            **extra_params,
        }
        print(f"[+] Descargando segmento: {label} ...")
        resp = requests.get(CFPB_API_URL, params=params, headers=headers, timeout=45)
        resp.raise_for_status()
        hits = resp.json().get("hits", {}).get("hits", [])

        added = 0
        for h in hits:
            src = h.get("_source", {})
            cid = sanitize_text(str(src.get("complaint_id", h.get("_id", "N/A"))), 64)
            if cid in unique_by_id:
                continue

            rec = {
                "complaint_id": cid,
                "date_received": sanitize_text(str(src.get("date_received", ""))[:10], 32),
                "product": sanitize_text(src.get("product"), 200),
                "sub_product": sanitize_text(src.get("sub_product"), 200),
                "issue": sanitize_text(src.get("issue"), 250),
                "sub_issue": sanitize_text(src.get("sub_issue"), 250),
                "company": sanitize_text(src.get("company"), 220),
                "state": sanitize_text(src.get("state"), 16),
                "company_response": sanitize_text(src.get("company_response"), 150),
                "timely": sanitize_text(src.get("timely"), 16),
                "narrative": sanitize_text(src.get("complaint_what_happened"), 900),
            }
            rec["record_hash"] = compute_hash(rec)
            unique_by_id[cid] = rec
            added += 1

        print(f"    -> Recibidos: {len(hits)} | Nuevos únicos: {added} | Acumulado: {len(unique_by_id)}")

    records = list(unique_by_id.values())
    random.Random(42).shuffle(records)
    return records[:target_unique]


def main():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    records = fetch_cfpb_complaints(target_unique=1000)

    if DB_PATH.exists():
        DB_PATH.unlink()

    con = duckdb.connect(str(DB_PATH))
    con.execute("""
        CREATE TABLE financial_complaints (
            record_hash VARCHAR PRIMARY KEY,
            complaint_id VARCHAR,
            date_received VARCHAR,
            product VARCHAR,
            sub_product VARCHAR,
            issue VARCHAR,
            sub_issue VARCHAR,
            company VARCHAR,
            state VARCHAR,
            company_response VARCHAR,
            timely VARCHAR,
            narrative VARCHAR
        )
    """)

    con.executemany(
        "INSERT OR IGNORE INTO financial_complaints VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (
                r["record_hash"], r["complaint_id"], r["date_received"], r["product"],
                r["sub_product"], r["issue"], r["sub_issue"], r["company"],
                r["state"], r["company_response"], r["timely"], r["narrative"]
            )
            for r in records
        ],
    )

    total_db = con.execute("SELECT COUNT(*) FROM financial_complaints").fetchone()[0]
    companies_db = con.execute("SELECT COUNT(DISTINCT company) FROM financial_complaints").fetchone()[0]
    untimely_db = con.execute("SELECT COUNT(*) FROM financial_complaints WHERE timely = 'No'").fetchone()[0]
    con.close()

    reg_counts = Counter()
    esc_counts = Counter()

    with SFT_PATH.open("w", encoding="utf-8") as f:
        for r in records:
            triage = build_deterministic_triage(r)
            reg_counts[triage["regulatory_framework"]] += 1
            esc_counts[triage["escalation_required"]] += 1

            user_prompt = (
                f"{SYSTEM_INSTRUCTION}\n\n"
                f"### QUEJA FINANCIERA (CFPB)\n"
                f"- Complaint ID: {r['complaint_id']}\n"
                f"- Entidad Financiera: {r['company']} | Estado: {r['state']}\n"
                f"- Fecha Recibida: {r['date_received']} | Respuesta Oportuna: {r['timely']}\n"
                f"- Producto: {r['product']} ({r['sub_product']})\n"
                f"- Problema Reportado: {r['issue']} ({r['sub_issue']})\n"
                f"- Narrativa del Consumidor: {r['narrative']}\n"
            )
            sample = {
                "conversations": [
                    {"role": "user", "content": user_prompt},
                    {"role": "assistant", "content": json.dumps(triage, ensure_ascii=False)},
                ]
            }
            f.write(json.dumps(sample, ensure_ascii=False) + "\n")

    print(f"\n[OK] DuckDB creada en: {DB_PATH}")
    print(f"     - Total quejas únicas en bóveda : {total_db}")
    print(f"     - Entidades financieras únicas  : {companies_db}")
    print(f"     - Respuestas fuera de tiempo    : {untimely_db}")
    print(f"     - Escalamiento requerido        : True={esc_counts[True]} | False={esc_counts[False]}")
    print("     - Distribución regulatoria:")
    for reg, cnt in reg_counts.most_common():
        print(f"       * {reg}: {cnt}")
    print(f"[OK] Dataset SFT listo en            : {SFT_PATH} ({len(records)} ejemplos únicos)")


if __name__ == "__main__":
    main()