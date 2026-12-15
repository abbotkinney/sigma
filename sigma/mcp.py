"MCP Streamable HTTP client with server-side credentials and outbound URL checks."
import ipaddress
import json
import os
import socket
import uuid
from urllib.parse import urlparse

import requests

from . import store


class MCPError(RuntimeError):
    pass


def validate_endpoint_url(url):
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise MCPError("MCP endpoint must be an absolute HTTP(S) URL")
    if parsed.username or parsed.password:
        raise MCPError("Credentials must not be embedded in the endpoint URL")
    host = parsed.hostname.rstrip(".").lower()
    if parsed.scheme != "https" and host not in ("localhost", "127.0.0.1", "::1"):
        raise MCPError("Remote MCP endpoints must use HTTPS")
    try:
        addresses = {item[4][0] for item in socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)}
    except socket.gaierror as exc:
        raise MCPError("MCP endpoint hostname did not resolve") from exc
    for address in addresses:
        ip = ipaddress.ip_address(address.split("%", 1)[0])
        if not ip.is_global:
            raise MCPError("MCP endpoint resolves to a non-public network address")
    return url


class Client:
    PROTOCOL_VERSIONS = ("2026-07-28", "2025-11-25", "2025-06-18", "2025-03-26")

    def __init__(self, ep):
        self.ep = ep
        self.url = validate_endpoint_url(ep["url"])
        self.sid = None
        self.protocol_version = None
        self.session = requests.Session()
        self.session.trust_env = False
        self.headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if ep.get("auth_env"):
            token = os.getenv(ep["auth_env"])
            if not token:
                raise MCPError("Missing server credential environment variable: " + ep["auth_env"])
            self.headers["Authorization"] = "Bearer " + token

    def post(self, method, params=None, notify=False):
        body = {"jsonrpc": "2.0", "method": method, "params": params or {}}
        if not notify:
            body["id"] = str(uuid.uuid4())
        headers = dict(self.headers)
        if self.sid:
            headers["Mcp-Session-Id"] = self.sid
        if self.protocol_version:
            headers["MCP-Protocol-Version"] = self.protocol_version
        response = self.session.post(self.url, json=body, headers=headers, timeout=20, allow_redirects=False)
        if 300 <= response.status_code < 400:
            raise MCPError("MCP endpoint redirected; redirects are blocked for safety")
        if response.status_code >= 400:
            raise MCPError("MCP HTTP " + str(response.status_code) + ": " + response.text[:250])
        self.sid = response.headers.get("Mcp-Session-Id", self.sid)
        if notify or response.status_code == 202:
            return {}
        if "text/event-stream" in response.headers.get("content-type", ""):
            payload = None
            for event in response.text.split("\\n\\n"):
                data = "\\n".join(line[5:].strip() for line in event.splitlines() if line.startswith("data:"))
                if not data:
                    continue
                try:
                    candidate = json.loads(data)
                except ValueError:
                    continue
                if candidate.get("id") == body.get("id") or candidate.get("result") is not None or candidate.get("error"):
                    payload = candidate
            if payload is None:
                raise MCPError("No JSON-RPC result in MCP event stream")
        else:
            payload = response.json()
        if payload.get("error"):
            raise MCPError(payload["error"].get("message", "MCP error"))
        return payload.get("result", {})

    def initialize(self):
        last_error = None
        for version in self.PROTOCOL_VERSIONS:
            try:
                result = self.post("initialize", {
                    "protocolVersion": version,
                    "capabilities": {},
                    "clientInfo": {"name": "Sigma", "version": "0.3.0"},
                })
                negotiated = result.get("protocolVersion")
                if not negotiated:
                    raise MCPError("MCP server did not return a negotiated protocol version")
                self.protocol_version = negotiated
                self.post("notifications/initialized", notify=True)
                return result
            except MCPError as exc:
                last_error = exc
                self.sid = None
                self.protocol_version = None
        raise last_error or MCPError("MCP initialization failed")

    def tools(self):
        return self.post("tools/list").get("tools", [])

    def call(self, name, args):
        return self.post("tools/call", {"name": name, "arguments": args})


def discover(ep):
    client = Client(ep)
    handshake = client.initialize()
    return {
        "server_info": handshake.get("serverInfo", {}),
        "protocol_version": handshake.get("protocolVersion"),
        "tools": client.tools(),
    }


def assigned(role, eps):
    out = []
    for ep in eps:
        if ep["enabled"] and role in ep["roles"]:
            try:
                client = Client(ep)
                handshake = client.initialize()
                tools = client.tools()
                ep = store.update_endpoint_check(
                    ep["id"], "Connected", handshake.get("serverInfo", {}),
                    [{"name": t.get("name", ""), "description": t.get("description", ""), "inputSchema": t.get("inputSchema", {"type": "object", "properties": {}}), "annotations": t.get("annotations", {})} for t in tools],
                )
                for tool in tools:
                    out.append({"endpoint": ep, "tool": tool})
            except Exception as exc:
                store.update_endpoint_check(ep["id"], "Unavailable", {}, [])
                out.append({"endpoint": ep, "error": str(exc)})
    return out
