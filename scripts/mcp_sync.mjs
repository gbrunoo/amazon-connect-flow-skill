#!/usr/bin/env node
/**
 * Sync the tool list of an MCP server (for example an Amazon Bedrock AgentCore gateway) into
 * a JSON file you can use as `webhook.mcp.tools` of a CX designer MCP data request. The SDK has
 * no "sync tools" call (the console does it), so this calls `tools/list` itself.
 *
 *   MCP_API_KEY=... node scripts/mcp_sync.mjs <mcp-url> <out.json>
 *
 * Example code, provided as is (see DISCLAIMER.md). The key is sent as x-api-key and is never
 * written to the output file. Requires Node.js 18 or later (global fetch).
 */
import { writeFileSync } from 'node:fs';

const [url, out] = process.argv.slice(2);
const key = process.env.MCP_API_KEY || '';
if (!url || !out) {
  console.error('usage: MCP_API_KEY=... node scripts/mcp_sync.mjs <mcp-url> <out.json>');
  process.exit(2);
}

async function rpc(method, params = {}) {
  const res = await fetch(url, {
    method: 'POST',
    headers: {
      'content-type': 'application/json',
      accept: 'application/json, text/event-stream',
      ...(key && { 'x-api-key': key }),
    },
    body: JSON.stringify({ jsonrpc: '2.0', id: 1, method, params }),
  });
  const text = await res.text();
  if (!res.ok) throw new Error(`${method}: HTTP ${res.status} ${text.slice(0, 200)}`);
  const json = text.trim().startsWith('{') ? JSON.parse(text) : JSON.parse(text.split('data:').pop());
  if (json.error) throw new Error(`${method}: ${JSON.stringify(json.error)}`);
  return json.result;
}

// Same shape the console stores: {name, enabled, requestSchema, responseSchema}.
const schema = (s) => {
  const props = {};
  for (const [k, v] of Object.entries((s && s.properties) || {})) props[k] = { ...v, isSensitive: false };
  return {
    type: 'object',
    properties: props,
    isSensitive: false,
    ...(s && s.required && s.required.length ? { required: s.required } : {}),
  };
};

// tools/list is paginated (MCP pagination; AgentCore gateways page by default):
// follow nextCursor until the server stops returning one.
async function listAllTools() {
  const all = [];
  const seen = new Set();
  let cursor;
  do {
    const result = await rpc('tools/list', cursor ? { cursor } : {});
    all.push(...(result.tools || []));
    cursor = result.nextCursor;
    if (cursor && seen.has(cursor)) throw new Error(`tools/list: cursor repeated (${cursor}), stopping`);
    if (cursor) seen.add(cursor);
  } while (cursor);
  return all;
}

try {
  const tools = await listAllTools();
  const list = tools
    .filter((t) => !t.name.startsWith('x_amz_')) // gateway built-in tools, if any
    .map((t) => ({
      name: t.name,
      enabled: true,
      requestSchema: schema(t.inputSchema),
      responseSchema: { type: 'object', properties: {}, isSensitive: false },
    }))
    .sort((a, b) => a.name.localeCompare(b.name));
  writeFileSync(out, JSON.stringify({ syncedFrom: url, syncedAt: new Date().toISOString(), tools: list }, null, 2) + '\n');
  console.log(`${list.length} tools -> ${out}`);
  for (const t of list) console.log(`  ${t.name}  (${Object.keys(t.requestSchema.properties).join(', ')})`);
} catch (e) {
  console.error(e.message);
  process.exit(1);
}
