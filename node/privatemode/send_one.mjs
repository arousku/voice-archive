// `va items` cloud helper (ADR 0006, slice 1c). Sends ONE chat request through the Privatemode JS SDK
// (client-side attestation, end-to-end encryption). Python (src/voice_archive/cloud.py) starts it; do not run it
// by hand with real text.
//
// Usage: node send_one.mjs KEY_PATH TIMEOUT_SECONDS
// Stdin:  {model, messages, reasoning_effort, temperature, response_format}; other keys are not sent.
// Stdout: one JSON line, always with `attestation` ("ok" or "unknown"); on success also `content`,
//         `finish_reason` and `usage` {prompt_tokens, completion_tokens}. Never anything else.
// Stderr: one error-kind word only, never a message or a body (a body can repeat the prompt).
// Exit:   0 ok, 3 offline/network, 4 attestation, 5 timeout, 6 other API error, 7 setup (key, input,
//         SDK not installed: cd node/privatemode && npm ci).
import fs from 'node:fs';

const EXIT = { offline: 3, attestation: 4, timeout: 5, api: 6, setup: 7 };
const SENT_KEYS = ['model', 'messages', 'reasoning_effort', 'temperature', 'response_format'];
const NETWORK_CODES = new Set(['ENOTFOUND', 'ECONNREFUSED', 'ECONNRESET', 'ETIMEDOUT', 'EAI_AGAIN', 'ENETUNREACH',
  'EHOSTUNREACH', 'ENETDOWN', 'EPIPE', 'UND_ERR_CONNECT_TIMEOUT', 'UND_ERR_SOCKET', 'UND_ERR_HEADERS_TIMEOUT']);

let attestation = 'unknown';
let finished = false;

function finish(code, kind, extra = {}) {
  if (finished) return;
  finished = true;
  fs.writeSync(1, JSON.stringify({ attestation, ...extra }) + '\n');
  if (kind) fs.writeSync(2, kind + '\n');
  process.exit(code);
}

// Constructor names along the prototype chain: works without importing the error classes.
function classNames(err) {
  const names = [];
  for (let p = err && Object.getPrototypeOf(err); p && names.length < 10; p = Object.getPrototypeOf(p)) {
    if (p.constructor && p.constructor.name) names.push(p.constructor.name);
  }
  return names;
}

function isNetwork(err) {
  for (let e = err, depth = 0; e && depth < 6; e = e.cause, depth++) {
    if (typeof e.code === 'string' && NETWORK_CODES.has(e.code)) return true;
    if (e instanceof TypeError && /fetch failed/i.test(String(e.message))) return true;
  }
  return false;
}

function chatErrorCode(err) {
  const names = classNames(err);
  if (names.includes('APIConnectionTimeoutError')) return EXIT.timeout;
  if (names.includes('APIConnectionError') || isNetwork(err)) return EXIT.offline;
  return EXIT.api;
}

const KIND = { [EXIT.offline]: 'offline', [EXIT.attestation]: 'attestation', [EXIT.timeout]: 'timeout',
  [EXIT.api]: 'api', [EXIT.setup]: 'setup' };

process.on('uncaughtException', () => finish(EXIT.api, 'api'));
process.on('unhandledRejection', () => finish(EXIT.api, 'api'));

async function main() {
  const [keyPath, timeoutArg] = process.argv.slice(2);
  const timeoutSeconds = Number(timeoutArg);
  if (!keyPath || !(timeoutSeconds > 0)) return finish(EXIT.setup, 'setup');
  let key, request;
  try {
    if ((fs.statSync(keyPath).mode & 0o077) !== 0) return finish(EXIT.setup, 'setup');
    key = fs.readFileSync(keyPath, 'utf8').trim();
    const input = JSON.parse(fs.readFileSync(0, 'utf8'));
    request = Object.fromEntries(SENT_KEYS.filter((k) => k in input).map((k) => [k, input[k]]));
  } catch {
    return finish(EXIT.setup, 'setup');
  }
  if (!key || typeof request.model !== 'string' || !Array.isArray(request.messages)) return finish(EXIT.setup, 'setup');

  let PrivatemodeAI;
  try {
    ({ PrivatemodeAI } = await import('privatemode-ai'));
  } catch {
    return finish(EXIT.setup, 'setup');
  }
  // One attempt only: an SDK retry would send the text again without a line in cloud-sends.jsonl.
  setTimeout(() => finish(EXIT.timeout, 'timeout'), timeoutSeconds * 1000);
  const client = new PrivatemodeAI({
    apiKey: key, openAIOptions: { maxRetries: 0, timeout: timeoutSeconds * 1000 },
  });

  try {
    await client.verify(); // attestation of the deployment; throws when it fails
  } catch (err) {
    return isNetwork(err) ? finish(EXIT.offline, 'offline') : finish(EXIT.attestation, 'attestation');
  }
  attestation = 'ok';

  let response;
  try {
    response = await client.chat.completions.create(request);
  } catch (err) {
    const code = chatErrorCode(err);
    return finish(code, KIND[code]);
  }
  const choice = response?.choices?.[0];
  const content = choice?.message?.content;
  finish(0, null, {
    content: typeof content === 'string' ? content : null,
    finish_reason: typeof choice?.finish_reason === 'string' ? choice.finish_reason : null,
    usage: {
      prompt_tokens: Number.isInteger(response?.usage?.prompt_tokens) ? response.usage.prompt_tokens : null,
      completion_tokens: Number.isInteger(response?.usage?.completion_tokens) ? response.usage.completion_tokens : null,
    },
  });
}

main().catch(() => finish(EXIT.api, 'api'));
