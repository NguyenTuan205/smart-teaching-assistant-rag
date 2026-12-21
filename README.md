# Academic LMS & RAG AI Assistant

A full-stack Learning Management System (LMS) integrated with a Retrieval-Augmented Generation (RAG) AI teaching assistant. Instructors and administrators can manage courses and upload course materials (PDF, DOCX, TXT), while students can ask course-scoped questions and receive real-time streamed answers grounded in course documents with page-level source citations.

## Architecture

```mermaid
flowchart LR
    FE["React + Vite Frontend (:5173)"] -->|REST API + SSE| BE["Django REST Framework Backend (:8000)"]
    BE -->|ORM| DB["MySQL 8.0 (:3308)"]
    BE -->|Vector Search & Indexing| CHROMA["ChromaDB (:8001)"]
    BE -->|LLM Streaming & Query Rewrite| GEMINI["Google Gemini API"]
    BE -->|OAuth Token Verification| GOOGLE["Google OAuth 2.0"]
```

## Key Features

- **Role-Based Access Control (RBAC):** Supports `Admin`, `Teacher`, and `Student` roles with Google OAuth 2.0 sign-in and JWT (`SimpleJWT`) authentication.
- **RAG Document Ingestion Pipeline:** Parses PDF (via PyMuPDF with header/footer clipping), DOCX, and TXT files, chunks text with overlap using LangChain, generates multilingual embeddings (`paraphrase-multilingual-MiniLM-L12-v2`), and indexes chunks with page/course metadata in ChromaDB. Includes MD5 checksum deduplication per course.
- **Real-Time Multi-Turn AI Chat:** Integrates Google Gemini with Server-Sent Events (SSE) response streaming, history-aware query rewriting, persistent chat sessions, and source citations (document title, page number, and text snippet).
- **Course & User Administration:** Modular RESTful APIs for courses, enrollments, grades, and bulk Excel import (`pandas` / `openpyxl`) for users, courses, and course assignments.
- **Dockerized Multi-Service Stack:** Reproducible local deployment via Docker Compose (Django, React, MySQL with healthchecks, phpMyAdmin, and ChromaDB).

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend** | Python 3.12, Django 6, Django REST Framework, SimpleJWT, PyMuPDF, python-docx, pandas, openpyxl |
| **AI / RAG** | LangChain, Google Gemini (`langchain-google-genai`), HuggingFace Sentence Transformers, ChromaDB |
| **Database** | MySQL 8.0, ChromaDB (Vector Store) |
| **Frontend** | React 19, Vite, Tailwind CSS, Axios, React Router, `@react-oauth/google` |
| **DevOps** | Docker, Docker Compose |

## Project Structure

```text
chatbox-rag/
├── backend/
│   ├── config/         # Django settings, root URLs, RBAC permissions
│   ├── users/          # Google OAuth 2.0, JWT auth, user management & Excel import
│   ├── courses/        # Course CRUD, enrollments, grades & Excel import
│   ├── documents/      # File upload, MD5 deduplication, RAG parsing & ChromaDB indexing
│   ├── chat/           # History-aware RAG retrieval, Gemini SSE streaming & chat sessions
│   └── Dockerfile
├── frontend/           # React + Vite SPA
├── docker-compose.yml
└── .env.example
```

## Quick Start (Docker)

### 1. Configure Environment Variables

Copy the example environment files and update the placeholder values (`SECRET_KEY`, database passwords, etc.):

```bash
cp .env.example .env
cp frontend/.env.example frontend/.env
```

### 2. Obtain a Gemini API Key (and Google OAuth Credentials)

1. Go to [Google AI Studio](https://aistudio.google.com/apikey) and sign in with your Google account.
2. Click **Create API key**, copy the generated key, and paste it into `GOOGLE_API_KEY` in your `.env` file.
3. *(For Google Sign-In)* Create an OAuth 2.0 Web Client ID in [Google Cloud Console](https://console.cloud.google.com/apis/credentials) with authorized JavaScript origin `http://localhost:5173`, then set `CLIENT_ID` (in `.env`) and `VITE_GOOGLE_CLIENT_ID` (in `frontend/.env`).

### 3. Start All Services

```bash
docker compose up --build
```

Wait a few minutes on the first build for Docker images, Python/Node dependencies, MySQL, ChromaDB, and Django migrations to finish initializing.

### 4. Access the Application

- **Frontend (Web App):** `http://localhost:5173`
- **Backend API & Django Admin:** `http://localhost:8000/admin/`
- **phpMyAdmin:** `http://localhost:8081`
- **ChromaDB:** `http://localhost:8001`

### 5. Create an Admin Account

**Option A — Django CLI:**
```bash
docker compose exec backend python manage.py createsuperuser
```

**Option B — Promote a Google OAuth User:**
1. Sign in once with your Google account on the web app.
2. Open phpMyAdmin (`http://localhost:8081`) with `root` and `MYSQL_ROOT_PASSWORD` from `.env`.
3. In the `users_user` table, update your account's `role` column to `ADMIN` and refresh the app.

## Core API Endpoints

| Prefix | Description |
| :--- | :--- |
| `/api/users/` | Google OAuth login, JWT refresh, user profile (`/auth/me/`), user CRUD, bulk Excel import |
| `/api/courses/` | Course CRUD, teacher/student assignment, grade updates, bulk Excel import |
| `/api/documents/` | Course material upload, status tracking, metadata update, synchronized DB + vector deletion |
| `/api/chat/` | Chat session list, paginated message history, SSE streaming RAG Q&A |
