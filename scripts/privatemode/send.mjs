// One-off Privatemode test (ADR 0005 amendment (d)). Reads captured notes payloads, sends each through the
// Privatemode JS SDK (client-side attestation + end-to-end encryption), writes answers to a mode-600 JSON.
// Prints ids, timings and token counts only. Usage: node send.mjs MODEL INPUT.json OUTPUT.json [EFFORT]
// EFFORT: reasoning_effort (none ... max, amendment (e)); left out = the vendor's default.
import fs from 'node:fs';
import { PrivatemodeAI } from 'privatemode-ai';
const [model, input, output, effort] = process.argv.slice(2);
const key = fs.readFileSync(process.env.HOME + '/.local/state/voice-archive/privatemode.key', 'utf8').trim();
if ((fs.statSync(process.env.HOME + '/.local/state/voice-archive/privatemode.key').mode & 0o077) !== 0) throw new Error('key file not mode 600');
const client = new PrivatemodeAI({ apiKey: key });
const payloads = JSON.parse(fs.readFileSync(input, 'utf8'));
const answers = {};
for (const [id, p] of Object.entries(payloads)) {
  const t0 = Date.now();
  const r = await client.chat.completions.create({
    model, messages: p.messages, temperature: Number(process.env.TEMP ?? 0), ...(effort ? { reasoning_effort: effort } : {}),
    response_format: { type: 'json_schema', json_schema: { name: 'notes', schema: p.format, strict: false } },
  });
  answers[id] = JSON.parse(r.choices[0].message.content);
  console.log(id, ((Date.now() - t0) / 1000).toFixed(1) + ' s', 'in', r.usage?.prompt_tokens, 'out', r.usage?.completion_tokens,
    'reasoning', r.usage?.completion_tokens_details?.reasoning_tokens);
}
const fd = fs.openSync(output, 'wx', 0o600);
fs.writeSync(fd, JSON.stringify(answers, null, 1)); fs.closeSync(fd);
console.log('answers (mode 600):', output);
