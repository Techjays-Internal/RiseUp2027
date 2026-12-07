// Serves the simulator page and forwards /v1/* and /health to the subAPI gateway.
// Page and gateway then share one address, so the browser needs no CORS permission.
// Usage (Node 22+, no installs):   node serve.mjs
import http from 'node:http';
import { readFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const PORT = Number(process.env.SIM_PORT || 8081);
const GATEWAY_HOST = '127.0.0.1';
const GATEWAY_PORT = Number(process.env.SUBAPI_PORT || 8787);
const here = path.dirname(fileURLToPath(import.meta.url));

http.createServer(async (req, res) => {
  const urlPath = req.url.split('?')[0];

  if (urlPath.startsWith('/v1/') || urlPath === '/health') {
    const up = http.request({
      host: GATEWAY_HOST, port: GATEWAY_PORT, path: req.url, method: req.method,
      headers: { ...req.headers, host: `${GATEWAY_HOST}:${GATEWAY_PORT}` }
    }, upstream => {
      res.writeHead(upstream.statusCode, upstream.headers);
      upstream.pipe(res);
    });
    up.on('error', err => {
      res.writeHead(502, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ error: { message: 'Gateway not reachable (' + err.code + '). Is npm start running in ~/subapi?' } }));
    });
    req.pipe(up);
    return;
  }

  const name = urlPath === '/' ? 'bad-news-simulator.html' : path.basename(decodeURIComponent(urlPath.slice(1)));
  try {
    const data = await readFile(path.join(here, name));
    res.writeHead(200, { 'Content-Type': name.endsWith('.html') ? 'text/html; charset=utf-8' : 'application/octet-stream' });
    res.end(data);
  } catch {
    res.writeHead(404, { 'Content-Type': 'text/plain' });
    res.end('Not found');
  }
}).listen(PORT, () => {
  console.log(`Simulator: http://localhost:${PORT}/bad-news-simulator.html`);
  console.log(`Forwarding /v1 and /health to http://${GATEWAY_HOST}:${GATEWAY_PORT}`);
});
