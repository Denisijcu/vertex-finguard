from pathlib import Path
import duckdb
from fastmcp import FastMCP

mcp = FastMCP("vertex-finguard")
DB_PATH = Path(__file__).resolve().parent.parent / "data" / "vertex_finguard.duckdb"


def _run_query(sql: str, params: list) -> list[dict]:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        cur = con.execute(sql, params)
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]
    finally:
        con.close()


@mcp.tool()
def search_complaints(query: str, state: str = "", untimely_only: bool = False, limit: int = 10) -> list[dict]:
    """Busca quejas del CFPB por Complaint ID, entidad financiera, producto, problema o narrativa."""
    like_q = f"%{query.strip().lower()}%"
    safe_limit = max(1, min(limit, 50))
    sql = """
        SELECT record_hash, complaint_id, date_received, company, product,
               issue, state, timely, company_response
        FROM financial_complaints
        WHERE (LOWER(complaint_id) LIKE ?
            OR LOWER(company) LIKE ?
            OR LOWER(product) LIKE ?
            OR LOWER(issue) LIKE ?
            OR LOWER(narrative) LIKE ?)
    """
    params: list = [like_q, like_q, like_q, like_q, like_q]

    if state.strip():
        sql += " AND UPPER(state) = ?"
        params.append(state.strip().upper())

    if untimely_only:
        sql += " AND timely = 'No'"

    sql += " ORDER BY date_received DESC LIMIT ?"
    params.append(safe_limit)
    return _run_query(sql, params)


@mcp.tool()
def get_untimely_escalations(limit: int = 15) -> list[dict]:
    """Devuelve las quejas más recientes donde la entidad financiera respondió fuera de tiempo (Timely = No)."""
    safe_limit = max(1, min(limit, 50))
    return _run_query(
        """
        SELECT record_hash, complaint_id, date_received, company, product, issue, state
        FROM financial_complaints
        WHERE timely = 'No'
        ORDER BY date_received DESC
        LIMIT ?
        """,
        [safe_limit],
    )


@mcp.tool()
def audit_financial_entity(company_name: str) -> dict:
    """Audita el perfil de riesgo regulatorio y tasa de respuestas fuera de tiempo de una entidad financiera."""
    like_c = f"%{company_name.strip().lower()}%"
    rows = _run_query(
        """
        SELECT complaint_id, date_received, product, issue, state, timely, company_response
        FROM financial_complaints
        WHERE LOWER(company) LIKE ?
        ORDER BY date_received DESC
        LIMIT 30
        """,
        [like_c],
    )
    untimely_count = sum(1 for r in rows if str(r.get("timely", "")).lower() == "no")
    return {
        "company_query": company_name,
        "complaints_found": len(rows),
        "untimely_responses": untimely_count,
        "complaints": rows,
    }


if __name__ == "__main__":
    mcp.run()