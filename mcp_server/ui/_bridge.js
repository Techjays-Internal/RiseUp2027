// Minimal MCP Apps "view" bridge (no SDK, no build step).
// Speaks JSON-RPC 2.0 over postMessage with the host, per the MCP Apps spec
// (io.modelcontextprotocol/ui): ui/initialize -> ui/notifications/initialized ->
// host sends ui/notifications/tool-input and ui/notifications/tool-result.
const MCPApp = (() => {
  let nextId = 1;
  const pending = new Map();
  let onResult = null;
  let onInput = null;

  const send = (msg) => window.parent.postMessage(msg, "*");
  const request = (method, params) =>
    new Promise((resolve, reject) => {
      const id = nextId++;
      pending.set(id, { resolve, reject });
      send({ jsonrpc: "2.0", id, method, params });
    });
  const notify = (method, params) => send({ jsonrpc: "2.0", method, params });

  window.addEventListener("message", (event) => {
    if (event.source !== window.parent) return;
    const msg = event.data;
    if (!msg || msg.jsonrpc !== "2.0") return;
    if (msg.id !== undefined && !msg.method && pending.has(msg.id)) {
      const p = pending.get(msg.id);
      pending.delete(msg.id);
      msg.error ? p.reject(msg.error) : p.resolve(msg.result);
      return;
    }
    if (msg.method === "ui/notifications/tool-input" && onInput) onInput(msg.params.arguments || {});
    if (msg.method === "ui/notifications/tool-result" && onResult) onResult(MCPApp.data(msg.params));
    if (msg.method === "ui/resource-teardown") send({ jsonrpc: "2.0", id: msg.id, result: {} });
  });

  const reportSize = () => {
    const height = Math.ceil(document.body.getBoundingClientRect().height) + 4;
    notify("ui/notifications/size-changed", { width: document.body.scrollWidth, height });
  };

  return {
    async connect(name) {
      const init = await request("ui/initialize", {
        protocolVersion: "2026-01-26",
        appInfo: { name, version: "0.1.0" },
        appCapabilities: {},
      });
      if (init && init.hostContext && init.hostContext.theme) document.documentElement.dataset.theme = init.hostContext.theme;
      notify("ui/notifications/initialized", {});
      new ResizeObserver(reportSize).observe(document.body);
      return init;
    },
    set ontoolresult(fn) { onResult = fn; },
    set ontoolinput(fn) { onInput = fn; },
    // Pull the JSON payload out of a CallToolResult.
    data(result) {
      if (result && result.structuredContent) return result.structuredContent;
      const text = result && result.content && result.content.find((c) => c.type === "text");
      try { return JSON.parse(text.text); } catch { return {}; }
    },
    // Call a server tool through the host (e.g. add_to_cart from a button).
    async callTool(name, args) {
      const result = await request("tools/call", { name, arguments: args });
      if (result && result.isError) throw new Error((result.content && result.content[0] && result.content[0].text) || "Tool failed");
      return MCPApp.data(result);
    },
    // Put a message into the chat as if the shopper typed it.
    sendMessage: (text) => request("ui/message", { role: "user", content: { type: "text", text } }),
  };
})();

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const money = (n) => "$" + Number(n || 0).toFixed(2);
const stars = (r) => (r ? "★ " + Number(r).toFixed(1) : "No ratings");
