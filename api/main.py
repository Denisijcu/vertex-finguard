import json
import re
from pathlib import Path
import duckdb
import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, ValidationError

app = FastAPI(title="Vertex-FinGuard API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4200"],
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "vertex_finguard.duckdb"
LM_STUDIO_URL = "http://127.0.0.1:1234/v1/chat/completions"
MODEL_ID = "vertex-finguard-2b"  # Ajusta al ID exacto en LM Studio

SYSTEM_INSTRUCTION = (
    "Eres Vertex-FinGuard, un agente de cumplimiento regulatorio financiero y gestión de riesgos (FinTech/Banking Compliance). "
    "Analiza la queja del consumidor del CFPB y devuelve ÚNICAMENTE un objeto JSON válido con el puntaje de riesgo, "
    "el marco regulatorio federal aplicable, alerta de escalamiento y un protocolo táctico de 3 pasos para remediación. "
    "No agregues texto fuera del JSON."
)


class TriageRequest(BaseModel):
    complaint_id: str = Field(..., min_length=3, max_length=64)


class FinGuardTriageSchema(BaseModel):
    complaint_id: str
    company: str
    product: str
    issue: str
    risk_score: int = Field(..., ge=0, le=100)
    regulatory_framework: str
    escalation_required: bool
    state: str
    timely_response: str
    compliance_summary: str
    remediation_protocol: list[str]


def _query_db(sql: str, params: list) -> list[dict]:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        cur = con.execute(sql, params)
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]
    finally:
        con.close()


def _strip_code_fences(text: str) -> str:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


@app.get("/api/v1/complaints")
def list_complaints(
    q: str = Query(default="", max_length=120),
    timely: str = Query(default="ALL"),
    state: str = Query(default="", max_length=8),
    limit: int = Query(default=25, ge=1, le=100),
):
    sql = """
        SELECT record_hash, complaint_id, date_received, product, sub_product,
               issue, sub_issue, company, state, company_response, timely, narrative
        FROM financial_complaints
        WHERE 1=1
    """
    params: list = []

    if q.strip():
        like_q = f"%{q.strip().lower()}%"
        sql += (
            " AND (LOWER(complaint_id) LIKE ? OR LOWER(company) LIKE ? "
            "OR LOWER(product) LIKE ? OR LOWER(issue) LIKE ? OR LOWER(narrative) LIKE ?)"
        )
        params.extend([like_q, like_q, like_q, like_q, like_q])

    if timely in ("Yes", "No"):
        sql += " AND timely = ?"
        params.append(timely)

    if state.strip():
        sql += " AND UPPER(state) = ?"
        params.append(state.strip().upper())

    sql += " ORDER BY date_received DESC LIMIT ?"
    params.append(limit)
    return {"items": _query_db(sql, params)}


@app.post("/api/v1/triage")
async def run_triage(req: TriageRequest):
    rows = _query_db(
        "SELECT * FROM financial_complaints WHERE complaint_id = ? LIMIT 1",
        [req.complaint_id.strip()],
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Queja no encontrada en DuckDB")

    r = rows[0]
    prompt = (
        f"{SYSTEM_INSTRUCTION}\n\n"
        f"### QUEJA FINANCIERA (CFPB)\n"
        f"- Complaint ID: {r['complaint_id']}\n"
        f"- Entidad Financiera: {r['company']} | Estado: {r['state']}\n"
        f"- Fecha Recibida: {r['date_received']} | Respuesta Oportuna: {r['timely']}\n"
        f"- Producto: {r['product']} ({r['sub_product']})\n"
        f"- Problema Reportado: {r['issue']} ({r['sub_issue']})\n"
        f"- Narrativa del Consumidor: {r['narrative']}\n"
    )

    payload = {
        "model": MODEL_ID,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.1,
        "repeat_penalty": 1.15,
        "max_tokens": 512,
    }

    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(LM_STUDIO_URL, json=payload)
        if resp.status_code != 200:
            raise HTTPException(status_code=502, detail=f"Error en LM Studio: {resp.text}")

    raw_content = _strip_code_fences(resp.json()["choices"][0]["message"]["content"])

    try:
        parsed = FinGuardTriageSchema.model_validate_json(raw_content).model_dump()
    except (json.JSONDecodeError, ValidationError):
        return {
            "record_hash": r["record_hash"],
            "valid_json": False,
            "raw_output": raw_content,
        }

    return {"record_hash": r["record_hash"], "valid_json": True, "triage": parsed}