# CodeDrift AI

### Autonomous API Breaking-Change & Dependency Degradation Guard

CodeDrift AI is a web-based tool that scans a GitHub repository,
identifies project dependencies, checks for potential breaking changes,
and presents the findings with risk classifications in an interactive
dashboard.

The goal is to help developers understand the possible impact of
dependency updates before they introduce compatibility problems into an
application.

## Live Demo

-   **Frontend:**
    https://codedrift-ai-autonomous-api-breakin.vercel.app/
-   **Backend API:** https://codedrift-ai-backend.onrender.com
-   **API documentation (Swagger):**
    https://codedrift-ai-backend.onrender.com/docs

> **Note:** The backend is hosted on Render's free instance. After a
> period of inactivity, its first request may take longer while the
> service starts.

## Key Features

-   **GitHub repository scanning:** Submit a repository URL for
    analysis.
-   **Dependency extraction:** Detect project information and extract
    supported dependencies from repository files.
-   **Breaking-change detection:** Check dependencies against the
    breaking-change rules available in the project.
-   **Maven API verification:** For supported Java Maven artifacts,
    compare compiled public APIs across two versions.
-   **Risk analysis:** Classify detected findings into High, Medium, and
    Low risk levels.
-   **Verification status:** Distinguish findings checked against actual
    library APIs from rule-based or mock findings.
-   **Dashboard:** View dependency information, findings, risk
    summaries, and scan results.
-   **Scan history and reporting:** Review previous scans and use the
    available report functionality.

### How Maven API verification works

For a supported Maven dependency, CodeDrift AI can retrieve the selected
old and new artifact versions from Maven Central, inspect their compiled
Java APIs, and compare the results.

The backend uses Java's `javap` utility to inspect public and protected
API information. This helps identify changes such as removed classes,
removed methods, and certain signature changes.

**Verification coverage is currently limited to the Maven workflow
implemented in this project.** Not every dependency or finding is
necessarily verified against a compiled API.

## Technology Stack

  Component                   Technologies
  --------------------------- -------------------------
  Frontend                    React, TypeScript, Vite
  Backend                     Python, FastAPI
  Repository operations       Git, GitPython
  Java API inspection         Java JDK, `javap`
  Java dependency artifacts   Maven Central
  Containerization            Docker
  Frontend hosting            Vercel
  Backend hosting             Render

## System Workflow

``` text
User submits GitHub repository URL
                |
                v
         React frontend
                |
                v
          FastAPI backend
                |
                v
       Clone and inspect repository
                |
                v
      Detect project type and extract
              dependencies
                |
                v
       Breaking-change detection
                |
                v
    Maven API verification (supported
       Java dependencies, when used)
                |
                v
           Risk analysis
                |
                v
      Results returned to frontend
                |
                v
       Dashboard and scan history
```

## Project Structure

The main project directory is organized approximately as follows:

``` text
CodeDrift AI/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   └── services/
│   │       ├── api_verifier.py
│   │       └── breaking_change_detector.py
│   ├── requirements.txt
│   ├── Dockerfile
│   └── test_api_verifier.py
│
└── frontend/
    ├── src/
    │   └── services/
    │       └── api.ts
    ├── package.json
    ├── package-lock.json
    └── ...
```

## Run Locally

### Prerequisites

Install the following:

-   Python 3.11
-   Node.js and npm
-   Git
-   A Java JDK that provides the `javap` command (required for Maven API
    verification)

### 1. Clone the repository

``` bash
git clone https://github.com/Naitik21-ux/CodeDrift-AI-Autonomous-API-Breaking-Change-Dependency-Degradation-Guard.git
cd "CodeDrift AI"
```

If your repository checkout contains the project inside a parent
directory, first change into the `CodeDrift AI` directory before running
the commands below.

### 2. Start the backend

Open a terminal in the `backend` directory:

``` bash
cd backend
```

Create and activate a virtual environment.

**Windows PowerShell:**

``` powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**macOS / Linux:**

``` bash
python3 -m venv venv
source venv/bin/activate
```

Install Python dependencies:

``` bash
pip install -r requirements.txt
```

Make sure Git and Java are available in your terminal:

``` bash
git --version
java -version
javap -version
```

If `java` or `javap` is not recognized, install a JDK and configure
`JAVA_HOME` and your system `PATH`.

Start FastAPI:

``` bash
uvicorn app.main:app --reload --port 8000
```

The backend should now be available at:

-   Health endpoint: http://localhost:8000/
-   Swagger API documentation: http://localhost:8000/docs

### 3. Start the frontend

Open a second terminal in the `frontend` directory:

``` bash
cd frontend
npm install
```

Create a `.env.local` file in the frontend directory:

``` env
VITE_API_BASE_URL=http://localhost:8000
```

Start the Vite development server:

``` bash
npm run dev
```

Open the local URL printed by Vite in your terminal (commonly
http://localhost:5173).

### 4. Build the frontend

To create a production build:

``` bash
npm run build
```

Vite generates the production files in the `dist` directory.

## API Overview

The backend currently exposes the following main endpoints:

  Method   Endpoint   Purpose
  -------- ---------- ---------------------------------------------------
  `GET`    `/`        Backend health check
  `POST`   `/scan`    Scan a GitHub repository and analyze dependencies

The scan endpoint accepts a repository URL and can also accept optional
dependency comparison details:

``` json
{
  "repo_url": "https://github.com/owner/repository",
  "library": "org.apache.commons:commons-lang3",
  "old_version": "3.14.0",
  "new_version": "3.15.0"
}
```

The `library`, `old_version`, and `new_version` fields are optional.
They are used when requesting a specific dependency-version comparison
supported by the backend.

For the full interactive API schema, run the backend and open `/docs`.

## Testing

Run the backend test suite from the backend directory:

``` bash
python -m pytest -v
```

The project has previously passed **24 backend tests** in the
development environment. Run the test suite in your current environment
to confirm its status after any changes.

## Deployment

The current live deployment uses:

-   **Frontend:** Vercel
-   **Backend:** Render
-   **Backend container:** Docker

### Frontend environment variable

Configure this variable in the Vercel project settings:

``` env
VITE_API_BASE_URL=https://codedrift-ai-backend.onrender.com
```

### Backend environment variable

Configure the frontend origin in the Render service environment:

``` env
FRONTEND_URL=https://codedrift-ai-autonomous-api-breakin.vercel.app
```

The backend uses this value in its CORS configuration to allow requests
from the deployed frontend.

The backend Docker image installs Git and a Java JDK so repository
operations and Java API inspection can run in the hosted environment.

## Current Scope and Limitations

-   API-level verification is implemented for the supported Maven
    artifact workflow; it is not a universal verifier for every language
    or package manager.
-   Detection coverage depends on the dependency formats and
    breaking-change rules supported by the current implementation.
-   Some findings may be rule-based or mock findings rather than
    independently verified API changes. The dashboard's verification
    status should be used to distinguish them.
-   The Render free instance may sleep when inactive, which can make the
    first request slower.
-   The hosted service should be tested with the target repository and
    dependency versions before relying on its results.

## Future Enhancements

-   Add support for more package ecosystems and programming languages.
-   Expand API compatibility checks and breaking-change rule coverage.
-   Integrate repository checks into CI/CD pipelines.
-   Add continuous dependency monitoring.
-   Improve scan history persistence and reporting.
-   Explore deeper AI-assisted analysis of dependency changes.

## Contributors

**Naitik Agarwal**\
**Karan Dubey**\
**Preksha Agarwal**\
B.Tech -- Artificial Intelligence and Machine Learning\
GLA University, Mathura

## Project Links

-   [GitHub
    Repository](https://github.com/Naitik21-ux/CodeDrift-AI-Autonomous-API-Breaking-Change-Dependency-Degradation-Guard)
-   [Live
    Application](https://codedrift-ai-autonomous-api-breakin.vercel.app/)
-   [Backend API](https://codedrift-ai-backend.onrender.com)
-   [Swagger
    Documentation](https://codedrift-ai-backend.onrender.com/docs)


CodeDrinft AI also has a test repo for testing prupose
