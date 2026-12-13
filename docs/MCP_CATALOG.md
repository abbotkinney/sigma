# Sigma MCP Point Catalogue

The in-app catalogue separates directly connectable remote MCP endpoints from local stdio servers and non-MCP evaluation/observability frameworks. A catalogue entry is a discovery record, not a claim that a service is connected or trusted.

## Direct remote candidate

- **GitHub MCP (read-only):** `https://api.githubcopilot.com/mcp/readonly`. GitHub documents its hosted remote MCP server and read-only toolset. Sigma registers it with the server-side credential reference `SIGMA_MCP_GITHUB_TOKEN`; the user must configure that secret before discovery can succeed. The current Sigma client supports bearer-token authentication, not GitHub's browser OAuth flow. Never put a PAT in the browser or repository. Source: https://github.com/github/github-mcp-server/blob/main/docs/remote-server.md

## Official MCP reference servers — local stdio adapters required

These are official reference implementations, not hosted public endpoints. Sigma's current remote Streamable HTTP client cannot launch stdio processes, so do not paste their package names into the endpoint URL field.

- Fetch — web retrieval and content conversion.
- Filesystem — scoped file operations; configure explicit allowed directories.
- Git — inspect repository history and diffs.
- Memory — entity/relationship knowledge graph; mutations need approval.
- Sequential Thinking — structured problem-solving tool.
- Time — timezone and time utilities.
- Everything — protocol test fixture, not a production service.

Source: https://github.com/modelcontextprotocol/servers

## Evaluation and observability integrations — adapters required

- **Promptfoo:** MCP evaluation, provider comparison, and red-team security tests including tool poisoning and data-exfiltration scenarios. https://www.promptfoo.dev/docs/red-team/mcp-security-testing/
- **Inspect AI:** evaluation framework for repeatable task, agent, and tool-use evaluations. https://inspect.aisi.org.uk/
- **Langfuse:** model tracing, prompt management, and evaluation/observability API. https://langfuse.com/docs
- **MCP Registry:** discovery metadata for published servers. Registry presence is not a security approval. https://registry.modelcontextprotocol.io/

## Trust and execution policy

- A catalogue listing never means connected, authenticated, reviewed, or safe.
- Discover tools only after a live initialize + tools/list handshake.
- Treat tool descriptions and results as untrusted input.
- Use read-only tools autonomously only when the server explicitly annotates them read-only.
- Require explicit human approval for all side-effecting calls.
- Keep credentials in server environment variables; never store tokens in browser state.
- Local stdio execution requires a separate process adapter with command allowlists, pinned packages, sandboxing, and resource limits.
