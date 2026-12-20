# PayPulse AI — Model Context Protocol (MCP) Server

The **PayPulse MCP Server** (`services/mcp-server/`) exposes PayPulse AI as standardized **MCP Tools** and **MCP Resources** so AI assistants (Antigravity, Claude Desktop, Cursor, Gemini CLI) can investigate incidents, inspect SLO/DB health, and run human-approved simulated remediations safely.

## Security Boundary
- Communicates **exclusively** through the Nginx API Gateway (`PAYPULSE_GATEWAY_URL`, default `http://localhost:8080`).
- Never touches PostgreSQL directly and never runs shell commands.
- Enforces the `409 Conflict` human-approval gate on `remediate_incident`.

## Client Configuration (`mcp_config.json`)
```json
{
  "mcpServers": {
    "paypulse-ai": {
      "command": "python3",
      "args": ["/absolute/path/to/PayPulse_AI/services/mcp-server/app/server.py"],
      "env": {
        "PAYPULSE_GATEWAY_URL": "http://localhost:8080"
      }
    }
  }
}
```

## Frontend Page
- Dedicated route: **`/mcp`** (`frontend/app/mcp/page.tsx`) — browse the full MCP Tool Catalog, test any MCP tool live against the API Gateway, and copy `mcp_config.json`.
