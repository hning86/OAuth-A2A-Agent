# Google ADK & A2A Token Propagation Blueprint

This directory contains a complete code blueprint demonstrating **End-to-End Google OAuth 2.0 Token Propagation** across a multi-agent system using the Google Agent Development Kit (ADK) and the Model Context Protocol (MCP).

---

## System Architecture

```mermaid
sequenceDiagram
    autonumber
    actor User as Client App (web_app/main.py / static)
    participant Router as Deployed Router Agent (router_agent/)
    participant Remote as Deployed Remote Agent (remote_agent/)
    participant MCP as Cloud Run MCP Server (mcp_server/)
    participant BQ as Google BigQuery

    User->>Router: stream_query(user_id, message, RunConfig custom_metadata)
    Note over Router: propagate_oauth_token_interceptor extracts user token<br/>and injects into request HTTP headers
    Router->>Remote: A2A Request (with X-User-OAuth-Token)
    Note over Remote: Middleware extracts token from header<br/>and stores in ContextVar. McpToolset reads it.
    Remote->>MCP: get_popular_names(state, limit) via SSE
    Note over Remote: Authenticates with GCP SA OIDC token.<br/>Propagates User BQ Access Token.
    MCP->>BQ: client = bigquery.Client(credentials=credentials)
    Note over MCP: Extracts user token from ctx.request_context.request.headers
    BQ-->>MCP: Query Results (Authorized by User IAM)
    MCP-->>Remote: Results
    Remote-->>Router: Formatted Answer
    Router-->>User: Response Stream
```

---

## Components

1. **Visual Web Application (`web_app/`)**:
   - A FastAPI dashboard application served at `http://localhost:8080/static/index.html`.
   - Centered, **self-closing popup OAuth window** to acquire user consent for BigQuery.
   - An interactive SVG blueprint that animates token particles moving along the connectors to show real-time token propagation across each component.
   - Real-time logger console showing the streamed output and execution trace.

2. **Router Agent (`router_agent/`)**:
   - Acts as the main orchestrator agent. Deployed to Vertex AI Agent Engine.
   - Uses a `RequestInterceptor` (`propagate_oauth_token_interceptor`) to extract the user's OAuth access token from the execution context and injects it into outbound A2A request headers (`X-User-OAuth-Token`).

3. **Remote Agent (`remote_agent/`)**:
   - Deployed to Vertex AI Agent Engine.
   - Receives the A2A call, extracts the token into an async-safe `contextvars.ContextVar`, resolves GCP Service Account OIDC identity tokens, and establishes an authenticated SSE connection to the Cloud Run MCP server, propagating the user's BigQuery token.

4. **MCP Server (`mcp_server/`)**:
   - Deployed to GCP Cloud Run.
   - Exposes the tool `get_popular_names` with a type-annotated `ctx: Context` parameter to hide the credential requirements from LLM tool definitions.
   - Resolves the token from header metadata at execution time, queries BigQuery using user permissions, and returns the data.

---

## Getting Started

### 1. Set Up Python Environment
We recommend using `uv` to manage python packages:
```bash
# Initialize venv and install dependencies
uv venv
source .venv/bin/activate
uv pip install -e .
```

### 2. Configure Local Secrets
Make sure to download your OAuth `client_secrets.json` from the Google Cloud Console (under APIs & Services > Credentials) and place it in the client folder:
* `client_app/client_secrets.json`

---

## Deployment Scripts

Each component has a shell deployment script to easily ship to GCP:

### 1. Deploy the MCP Server to Cloud Run
Builds the server image using Cloud Build and deploys to Cloud Run:
```bash
./mcp_server/deploy.sh
```

### 2. Deploy the Remote Agent to Vertex AI
Deploys the sub-agent into Vertex AI Agent Engine (Reasoning Engine):
```bash
./remote_agent/deploy.sh
```

### 3. Deploy the Router Agent to Vertex AI
Deploys the entrypoint coordinator agent into Vertex AI Agent Engine:
```bash
./router_agent/deploy.sh
```

### 4. Deploy the Visual Web Dashboard to Cloud Run
Deploys the visual dashboard to Cloud Run:
```bash
./web_app/deploy.sh
```

---

## Local Verification & Simulation

To test the system locally:

1. Copy `.env.example` to `.env` and configure your GCP variables (e.g. project name and region).
2. Start the local FastAPI server:
   ```bash
   uv run python web_app/main.py
   ```
3. Open your browser and navigate to:
   **`http://localhost:8080/static/index.html`**
4. Click **🔑 Authenticate** (which opens a popup to Google's consent screen).
5. Once authenticated, type in your query (e.g. *"Find the 5 most popular names in Wisconsin"*) and click **🚀 Run Simulation**.

---

## Troubleshooting & Gotchas

### 1. Reasoning Engine Startup Crashes (mTLS Telemetry Failures)
* **Symptom**: The deployed Vertex AI Reasoning Engine fails to start or respond, showing `UserCodeControlPlaneError` or `SSLError` when trying to connect to `telemetry.mtls.googleapis.com:443`.
* **Fix**: Disable Cloud Telemetry in the agent's environment:
  1. In the agent's `.env` configuration file, set `GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY=false`.
  2. Remove the `--otel_to_cloud` parameter from the `adk deploy` commands in the deployment scripts.

### 2. Authentication Errors on Cloud Run (`client_secrets.json` Not Found)
* **Symptom**: `FileNotFoundError: [Errno 2] No such file or directory: '/app/client_app/client_secrets.json'` when hitting `/api/auth_url`.
* **Fix**: Ensure `client_secrets.json` is packaged in the build context. Create a `.gcloudignore` file to overwrite the default `.gitignore` exclusions so that Cloud Build includes `client_secrets.json` during docker compilation.

### 3. Google OAuth `redirect_uri_mismatch` on Cloud Run
* **Symptom**: Google displays `Error 400: redirect_uri_mismatch` during the browser consent popup.
* **Fix**: Cloud Run load balancers perform SSL termination and forward traffic to the container using HTTP. You must dynamically detect if the container is running in Cloud Run (`K_SERVICE` env variable) and replace the redirect URI's scheme from `http://` to `https://` to match Google's credentials console.

