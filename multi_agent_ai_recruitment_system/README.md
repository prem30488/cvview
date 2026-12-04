# Multi-Agent AI Recruitment System

A runnable starter project using **FastAPI + LangGraph + Python NLP**. It accepts PDF/DOCX/TXT resumes, extracts skills, compares candidates with a job description, ranks candidates, and generates interview questions.

## Features
- Resume upload (PDF, DOCX, TXT)
- Hybrid PDF text extraction: native PDF text plus OCR fallback for sparse/scanned pages
- Resume profile displays experience and education details in structured tables, including extracted education years, degrees, universities, and grades
- Repeated work-experience sections across resume pages are combined during extraction
- Full extracted professional summaries are retained and displayed in an expanded profile field
- Job description submission
- Resume text extraction
- Agent workflow:
  1. Resume Parsing Agent
  2. Skill Extraction Agent
  3. Job Matching Agent
  4. Candidate Ranking Agent
  5. Interview Question Agent
- Explainable matching score and matched/missing skills
- Optional Ollama LLM integration; deterministic fallback works without an LLM
- FastAPI Swagger UI

> This is an academic/demo project, not an automated hiring decision system. Use scores only as decision support. Do not use protected characteristics or sensitive personal information for ranking. Human review is required.

## 1. Requirements
- Python 3.10+
- Optional: Ollama installed locally with a model such as `llama3.2`

## 2. Setup (Windows PowerShell)
```powershell
cd multi_agent_ai_recruitment_system
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000/docs

## 3. Optional Ollama setup
Install/start Ollama, then:
```powershell
ollama pull llama3.2
```
Set in `.env`:
```env
LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=llama3.2
```
If Ollama is unavailable, the system automatically uses the built-in rule-based extraction and question generation.

## 4. API workflow
1. `POST /jobs` with `title` and `description`
2. `POST /jobs/{job_id}/analyze` with one or more resume files (`files`)
3. `GET /jobs/{job_id}/results`

Example job:
```json
{
  "title": "Python Backend Developer",
  "description": "Looking for Python, FastAPI, REST API, PostgreSQL, Docker, AWS and 3+ years backend experience."
}
```

## 5. Project structure
```text
app/
  main.py             FastAPI endpoints
  agents.py           LangGraph multi-agent workflow
  llm.py              Optional Ollama LLM adapter
  schemas.py          Pydantic request/response models
  resume_parser.py    PDF/DOCX/TXT extraction
  scoring.py          Explainable skill matching
  storage.py          In-memory demo storage
  config.py           Environment configuration
```

## Notes
- For Docker deployment, Tesseract OCR is included and scanned PDF pages are OCRed automatically.
- Add authentication, consent, file retention/deletion controls, audit logs, malware scanning, and human review before any real deployment.
