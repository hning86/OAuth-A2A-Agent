# Google ADK & A2A Token Propagation Blueprint

This directory contains a complete code blueprint demonstrating **End-to-End Google OAuth 2.0 Token Propagation** across a multi-agent system using the Google Agent Development Kit (ADK) and the Model Context Protocol (MCP).

---

## System Architecture

```mermaid
sequenceDiagram
    autonumber
    actor User as Client Application (client_app/client_app.py)
    participant Router as Router Agent (router_agent/router_agent.py)
    participant Remote as Remote Agent (remote_agent/remote_agent.py)
    participant MCP as MCP Server (mcp_server/mcp_server.py)
    participant BQ as Google BigQuery

    User->>Router: Execute Agent (Pass oauth token in RunConfig custom_metadata)
    Note over Router: Interceptor extracts token from context<br/>and injects into X-User-OAuth-Token header
    Router->>Remote: A2A Request (with X-User-OAuth-Token HTTP Header)
    Note over Remote: Middleware extracts token from header<br/>and stores in ContextVar
    Remote->>MCP: get_popular_names(state, limit)
    Note over Remote: McpToolset header_provider reads token<br/>from ContextVar and puts in request headers
    MCP->>BQ: client = bigquery.Client(credentials=credentials)
    Note over MCP: Extracts token from context.request_context.request.headers
    BQ-->>MCP: Query Results (Authorized by User IAM)
    MCP-->>Remote: Results
    Remote-->>Router: Formatted Answer
    Router-->>User: Response
```

### Components

1. **Client Application (`client_app/client_app.py`)**:
   - Triggers the local Google OAuth 2.0 consent flow to fetch a dynamic access token.
   - Passes the token to the ADK runner inside the `RunConfig` payload under `custom_metadata`.

2. **Router Agent (`router_agent/router_agent.py`)**:
   - Acts as the entrypoint agent orchestrating routing.
   - Uses a `RequestInterceptor` (`propagate_oauth_token_interceptor`) to extract the user's OAuth access token from the runner context and injects it into the outbound A2A request headers (`X-User-OAuth-Token`).

3. **Remote Agent (`remote_agent/remote_agent.py`)**:
   - Runs as a standalone HTTP service exposed on port `8001`.
   - Uses `TokenExtractionMiddleware` to extract `X-User-OAuth-Token` from incoming request headers and store it in an async-safe `contextvars.ContextVar`.
   - Connects to the remote MCP server using `McpToolset` and passes a custom `header_provider` callback to dynamically inject the context token as `X-User-OAuth-Token` in the MCP connection headers.

4. **MCP Server (`mcp_server/mcp_server.py`)**:
   - A FastMCP server deployed to GCP Cloud Run.
   - Exposes the tool `get_popular_names(state: str, limit: int, ctx: Context)`.
   - Extracts the OAuth token from `ctx.request_context.request.headers` dynamically during tool execution, queries BigQuery on the user's behalf, and returns the query results.

---

## Architectural Deep Dives

### Out-of-band Token Propagation via HTTP Headers
To avoid exposing sensitive user access tokens and GCP project parameters to the LLM model schemas, the credentials are propagated completely **out-of-band** using HTTP headers:
- The function signature of `get_popular_names(state: str, limit: int, ctx: Context)` exposes **no token parameters** in its schema.
- Because `ctx: Context` is type-annotated, FastMCP automatically hides it from the tool description exposed to the LLM model.
- At execution time, FastMCP's dependency injection system populates the `ctx` object with the active connection session, enabling request header lookup.

---

### Vertex AI vs. Gemini Developer API Schema Differences
During multi-turn tool calling, you will notice a custom `VertexGemini` wrapper class in `remote_agent.py` that strips the `part_metadata` attributes.

#### Why is this necessary?
1. **API Schema Discrepancy**: 
   - **Gemini Developer API (AI Studio)** includes `part_metadata` (e.g. `{'is_user_input': True}`) in its payload to track dialogue characteristics.
   - **Vertex AI (Enterprise GCP)** does not support or define this field. Passing unrecognized metadata fields to the GCP gateway would cause `400 Bad Request` validation errors.
2. **SDK Client Guardrails**:
   - The unified `google-genai` SDK performs client-side verification. When running in Vertex AI mode (`vertexai=True`), the SDK throws a preemptive `ValueError` if it detects any Developer-API-exclusive fields like `part_metadata`.

#### How did `part_metadata` get there if we are running in Vertex AI mode?
- **ADK's A2A Serializer Mapping**: When messages travel between agents over the A2A HTTP network, ADK handles payload conversion:
  - During serialization, ADK packs framework state (like thought logs, video parameters, etc.) into the A2A part's metadata dictionary.
  - During deserialization on the Remote Agent server, ADK's [`convert_a2a_part_to_genai_part`](file:///Users/ninghai/.gemini/antigravity/scratch/adk_oauth_a2a_mcp/.venv/lib/python3.13/site-packages/google/adk/a2a/converters/part_converter.py) maps this metadata dictionary directly onto the GenAI SDK's `part_metadata` parameter.
- This creates an incompatibility because the SDK expects `part_metadata` to be empty/None when targeting Vertex AI endpoints.

#### The Solution:
- `VertexGemini` overrides `generate_content_async` in the Remote Agent to recursively clean all incoming contents and history parts, setting any `part_metadata` attributes to `None` before passing the payload to the Vertex client.

> [!NOTE]
> This framework serialization mapping mismatch is tracked internally under bug **b/520744396**.

---

## Getting Started

### 1. Set Up Python Environment
We recommend using `uv` to manage packages and run scripts:
```bash
# Set up a virtual environment and install dependencies
uv venv
source .venv/bin/activate

# Install dependencies
uv pip install google-adk[a2a] mcp google-cloud-bigquery uvicorn google-auth-oauthlib
```

### 2. Deploy the MCP Server to GCP
Deploy the MCP server container to GCP Cloud Run:
```bash
./mcp_server/deploy.sh
```
Note the resulting **Service URL** (e.g. `https://mcp-bigquery-server-xxx.us-central1.run.app`).

### 3. Start the Remote Agent Server
Start the Remote Agent service locally. Ensure it connects to your deployed Cloud Run service URL and injects a valid GCP Identity token:
```bash
export GCP_IDENTITY_TOKEN=$(gcloud auth print-identity-token)
export MCP_SERVER_URL="https://your-deployed-service-url/sse"

uv run uvicorn remote_agent.remote_agent:a2a_app --port 8001
```

### 4. Run the Client Simulation
In another terminal, execute the end-to-end simulation:
```bash
export GOOGLE_GENAI_USE_VERTEXAI=TRUE
uv run python main.py
```
This triggers the OAuth Consent screen on your browser, fetches your BigQuery user token, and routes the query successfully through the entire chain.
