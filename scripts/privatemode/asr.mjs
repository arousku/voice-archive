// One-off Privatemode ASR test (ADR 0005 amendment (l)). SENDS AUDIO to Privatemode (client-side attestation,
// end-to-end encryption). Reads a manifest {rec-id: audio path}, sends each file once, writes {rec-id: text} to a
// mode-600 JSON. Prints ids, timings and audio seconds only, never text.
// Usage: node asr.mjs MODEL MANIFEST.json OUTPUT.json --send-audio
import fs from 'node:fs';
import path from 'node:path';
import { PrivatemodeAI } from 'privatemode-ai';
const [model, manifest, output, flag] = process.argv.slice(2);
if (flag !== '--send-audio') throw new Error('this sends audio: add --send-audio (only after the owner approved)');
const keyPath = process.env.HOME + '/.local/state/voice-archive/privatemode.key';
if ((fs.statSync(keyPath).mode & 0o077) !== 0) throw new Error('key file not mode 600');
const client = new PrivatemodeAI({ apiKey: fs.readFileSync(keyPath, 'utf8').trim() });
const files = JSON.parse(fs.readFileSync(manifest, 'utf8'));
const texts = {};
for (const [id, file] of Object.entries(files)) {
  const t0 = Date.now();
  const blob = new File([fs.readFileSync(file)], path.basename(file));
  const r = await client.audio.transcriptions.create({ model, file: blob, language: 'fi', response_format: 'json' });
  texts[id] = String(r.text ?? '');
  console.log(id, ((Date.now() - t0) / 1000).toFixed(1) + ' s', 'audio', r.usage?.seconds, 's');
}
const fd = fs.openSync(output, 'wx', 0o600);
fs.writeSync(fd, JSON.stringify(texts, null, 1)); fs.closeSync(fd);
console.log('text (mode 600):', output);
