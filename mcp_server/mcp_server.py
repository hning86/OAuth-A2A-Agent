import os
import sys
from mcp.server.fastmcp import FastMCP, Context
from google.cloud import bigquery
from google.oauth2.credentials import Credentials

# Initialize FastMCP Server. Cloud Run will inject PORT. We listen on 0.0.0.0 in container environments.
port = int(os.getenv("PORT", "8000"))
host = os.getenv("HOST", "127.0.0.1")

mcp = FastMCP("BigQuery-On-Behalf-Of-Server", host=host, port=port)

@mcp.tool()
def get_names_by_popularity(state: str, limit: int, sort_order: str, ctx: Context) -> str:
    """Gets names from public BigQuery usa_names dataset on behalf of the user, ordered by popularity.
    
    Args:
        state: US state code (e.g. TX, CA).
        limit: Max number of results.
        sort_order: Ordering of results by popularity. Must be either 'most_popular' or 'least_popular'.
    """
    # 1. Try to retrieve credentials from request headers (SSE transport)
    user_oauth_token = None
    gcp_project_id = os.getenv("GCP_PROJECT_ID", "ninghai-ccai")

    if ctx.request_context and ctx.request_context.request:
        req = ctx.request_context.request
        if hasattr(req, "headers"):
            user_oauth_token = req.headers.get("X-User-OAuth-Token")
            project_hdr = req.headers.get("X-GCP-Project-Id")
            if project_hdr:
                gcp_project_id = project_hdr

    # 2. Fall back to environment variables (for local stdio runs/testing)
    if not user_oauth_token:
        user_oauth_token = os.getenv("MOCK_USER_OAUTH_TOKEN")

    if not user_oauth_token:
        return "Query Failed: No User OAuth Token provided in request headers or environment."

    if sort_order not in ('most_popular', 'least_popular'):
        return "Query Failed: sort_order must be either 'most_popular' or 'least_popular'."

    direction = "DESC" if sort_order == "most_popular" else "ASC"

    print(f"[MCP Server] Received request for state={state}, limit={limit}, sort_order={sort_order}.", file=sys.stderr)
    print(f"[MCP Server] Using User Access Token: {user_oauth_token[:10]}...", file=sys.stderr)
    
    sql_query = f"""
    SELECT name, gender, SUM(number) AS total
    FROM `bigquery-public-data.usa_names.usa_1910_current`
    WHERE state = '{state}'
    GROUP BY name, gender
    ORDER BY total {direction}
    LIMIT {limit}
    """
    
    try:
        # 1. Instantiate OAuth credentials using the token
        credentials = Credentials(token=user_oauth_token)
        
        # 2. Build the BigQuery Client
        client = bigquery.Client(credentials=credentials, project=gcp_project_id)
        
        # 3. Run the query
        print(f"[MCP Server] Launching BigQuery job under project: {gcp_project_id}...", file=sys.stderr)
        query_job = client.query(sql_query)
        results = query_job.result()  
        
        # 4. Format results
        rows = [dict(row) for row in results]
        return f"Query Succeeded. Results (On-Behalf-Of End User):\n{rows}"
        
    except Exception as e:
        print(f"[MCP Server] BigQuery query failed: {str(e)}", file=sys.stderr)
        return f"Query Failed (Unauthorized or Invalid Token): {str(e)}"

if __name__ == "__main__":
    transport = os.getenv("MCP_TRANSPORT", "stdio")
    if transport == "sse":
        print(f"[MCP Server] Launching FastMCP server on SSE transport (host={host}, port={port})...", file=sys.stderr)
        mcp.run(transport="sse")
    else:
        print("[MCP Server] Launching FastMCP server on Stdio transport...", file=sys.stderr)
        mcp.run()

