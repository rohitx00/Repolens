# RepoLens

**An Intelligent Visual Codebase Understanding and Exploration Platform**

> *Don't read the entire repository. Navigate it.*

RepoLens accepts a public GitHub repository URL and transforms its source code into an interactive representation of architecture, dependencies, relationships, execution flows, and evidence-backed RAG answers.

## Current Project Status

- **Phase 1 — Project Foundation and System Design:** Implemented
- **Phase 2 — GitHub Repository Ingestion:** Implemented
- **Phase 3 — Static Code Analysis:** Implemented
- **Phase 4 — Interactive Codebase Visualization:** Implemented
- **Phase 5 — RAG-Based Codebase Chat:** Implemented
- **Phase 6 — Contribution Intelligence:** Implemented
- **Phase 7 — Security, Testing and Deployment:** Implemented
- **Phase 8 — Code Quality & Refactoring Advisor:** Implemented

## Approved Technology Stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | React, Vite, Tailwind CSS, shadcn/ui, React Flow (`@xyflow/react`) |
| **Backend** | Python 3.12+, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2 |
| **Code Analysis** | Tree-sitter, Git, GitHub API *(Phases 2–3)* |
| **Database** | PostgreSQL 16 + `pgvector` |
| **AI & RAG** | Groq API, Jina Embeddings v2 Base Code, Custom Python RAG, PostgreSQL FTS + `pgvector` |

## Repository Structure

```text
Repolens/
├── .env.example            # Environment configuration template
├── docker-compose.yml      # PostgreSQL 16 + pgvector container
├── README.md
├── docs/                   # Architecture, SRS, SDD, schema, API, security, roadmap, logs
├── backend/                # Modular FastAPI monolith + SQLAlchemy + Alembic
└── frontend/               # React + Vite + Tailwind CSS + shadcn/ui dark-first UI
```

## Quick Start (Phase 1)

### 1. Configure Environment
```bash
cp .env.example .env
```

### 2. Start PostgreSQL + `pgvector`
```bash
docker compose up -d postgres
```

### 3. Backend Setup & Migrations
```bash
cd backend
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload
```

### 4. Frontend Setup
```bash
cd frontend
npm install
npm run dev
```

### 5. Full-Stack Containerized Deployment (Optional)
Run PostgreSQL + `pgvector`, FastAPI backend (with automatic Alembic migrations), and Nginx-served frontend in one command:
```bash
docker compose --profile full up --build -d
```
- Web UI: `http://localhost:8080`
- Backend API / OpenAPI docs: `http://localhost:8000/docs`

### 6. Automated Verification & Evaluation
```bash
backend/.venv/Scripts/ruff.exe check backend
backend/.venv/Scripts/pytest.exe -v backend/tests
npm run build --prefix frontend
```

## Documentation Index

- [Architecture](docs/architecture.md)
- [Software Requirements Specification (SRS)](docs/SRS.md)
- [Software Design Document (SDD)](docs/SDD.md)
- [Database Schema](docs/database-schema.md)
- [API Documentation](docs/API-documentation.md)
- [Security Specification](docs/security.md)
- [Development Roadmap](docs/development-roadmap.md)
- [Implementation Log](docs/implementation-log.md)
