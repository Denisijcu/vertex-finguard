# Vertex-FinGuard

Plataforma local de **cumplimiento regulatorio financiero (RegTech / Compliance)** y triage de riesgos **100% offline**, desarrollada por **Vertex Coders LLC**.

Ingesta expedientes reales de consumidores desde la API pública del **CFPB (*Consumer Financial Protection Bureau*)** en una bóveda analítica **DuckDB** con trazabilidad criptográfica **SHA-256**, ejecuta triage regulatorio mediante el modelo local **`vertex-finguard-2b`** (fine-tuned sobre `google/gemma-2-2b-it` con QLoRA en Unsloth), expone herramientas de auditoría vía **FastMCP** y ofrece una consola de Compliance bilingüe (`ES`/`EN`) en **Angular 22 (Zoneless + Signals + Material 3)**.

---

## Arquitectura

| Capa | Tecnología | Responsabilidad |
| :--- | :--- | :--- |
| **Ingesta y Ledger** | Python + CFPB Public API + DuckDB | Descarga balanceada de 1,000 quejas únicas (218 entidades, 162 respuestas fuera de tiempo y 5 marcos federales), sanitización OWASP LLM01 y hash **SHA-256**. |
| **Motor IA Local** | `vertex-finguard-2b` (GGUF `Q4_K_M`) | Clasificación regulatoria (FCRA, FDCPA, EFTA/Reg E, TILA/RESPA, UDAAP) en JSON estricto vía **LM Studio** (`127.0.0.1:1234`). |
| **Agente MCP** | FastMCP (`stdio`) | Herramientas `search_complaints`, `get_untimely_escalations` y `audit_financial_entity` para clientes MCP. |
| **Backend API** | FastAPI + Uvicorn (`127.0.0.1:8002`) + Pydantic | Consultas SQL parametrizadas a DuckDB (`read_only=True`) y validación estricta de esquema JSON sobre la salida del LLM. |
| **Consola Compliance** | Angular 22 + Signals + Material 3 | KPIs de incumplimiento SLA (`Timely=No`) y fraude, filtros rápidos por ley/estado, exportación JSON, ledger SHA-256 y Guía Compliance integrada. |

---

## Seguridad y Hardening (OWASP LLM Top 10)

- **OWASP LLM01 (Prompt Injection):** Sanitización de caracteres de control y neutralización de delimitadores de inyección en todas las narrativas ingeridas desde el CFPB antes de persistir o entrenar.
- **OWASP LLM05 (Improper Output Handling):** Validación estricta del esquema de respuesta del modelo mediante `FinGuardTriageSchema` (**Pydantic**) en FastAPI y renderizado seguro en Angular sin `innerHTML`.
- **SQL Injection Prevention:** Consultas 100% parametrizadas (`?`) en DuckDB tanto en FastAPI como en FastMCP bajo aislamiento `read_only=True`.
- **Trazabilidad Forense:** Cada queja recibe una huella determinista **SHA-256** (`record_hash`) visible en la consola y adjunta en los dictámenes JSON exportados.
- **Superficie Local Restringida:** FastAPI escucha exclusivamente en `127.0.0.1:8002` con CORS limitado a `http://localhost:4200`.

---

## Estructura del Repositorio

```text
vertex-finguard/
├── api/
│   └── main.py                       # Backend FastAPI (puerto 8002 + triage validado con Pydantic)
├── data/                             # Generado localmente (ignorado en git)
│   ├── vertex_finguard.duckdb        # Bóveda analítica CFPB con ledger SHA-256
│   └── vertex_finguard_sft.jsonl     # Dataset SFT sanitizado y balanceado (1,000 ejemplos)
├── frontend/                         # Consola Compliance Angular 22 Zoneless + Material 3 (ES/EN)
├── scripts/
│   └── build_finguard_dataset.py     # Ingesta segmentada CFPB -> DuckDB -> JSONL
├── server/
│   └── vertex_finguard_mcp.py        # Servidor FastMCP (stdio)
├── start-finguard.ps1                # Orquestador local de arranque en Windows (puerto 8002)
├── .gitignore
└── README.md
Instalación y Arranque Rápido
1. Preparar entorno Python e ingestar quejas del CFPB
PowerShell
python -m venv .env
.\.env\Scripts\Activate.ps1
pip install duckdb requests fastmcp fastapi uvicorn httpx pydantic

# Descargar 1,000 quejas únicas balanceadas y construir bóveda DuckDB
python .\scripts\build_finguard_dataset.py
2. Cargar el modelo local en LM Studio
Descarga vertex-finguard-2b (Q4_K_M GGUF) desde Hugging Face: Denisijcu/vertex-finguard-2b-gguf.

Cárgalo en LM Studio y levanta el servidor local en http://127.0.0.1:1234.

Verifica que MODEL_ID en api/main.py coincida con el identificador cargado en LM Studio.

3. Levantar Backend (8002) y Consola Compliance (4200)
Puedes iniciar ambos servicios automáticamente con .\start-finguard.ps1 o abrir dos terminales:

PowerShell
# Terminal 1 — Backend FastAPI
.\.env\Scripts\Activate.ps1
uvicorn api.main:app --host 127.0.0.1 --port 8002 --reload

# Terminal 2 — Frontend Angular 22
cd frontend
npm install
npx ng serve --open
Consola Compliance: http://localhost:4200

Swagger / OpenAPI: http://127.0.0.1:8002/docs

Integración MCP (mcp.json)
Expone las herramientas search_complaints, get_untimely_escalations y audit_financial_entity a cualquier cliente compatible con MCP:

JSON
{
  "mcpServers": {
    "vertex-finguard": {
      "command": "E:\\vertex-finguard\\.env\\Scripts\\python.exe",
      "args": [
        "E:\\vertex-finguard\\server\\vertex_finguard_mcp.py"
      ]
    }
  }
}
Desarrollado por Denis Sánchez Leyva — Vertex Coders LLC

vertexcoders.com | contact@vertexcoders.com