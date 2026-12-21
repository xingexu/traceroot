import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { createServer } from 'node:http';
import test from 'node:test';

test('a rejected intro stops research and flushes the streaming trace before exit', async (t) => {
  let modelRequests = 0;
  let exported = false;
  const server = createServer((req, res) => {
    req.resume();
    if (req.url === '/api/v1/public/traces') {
      exported = true;
      res.writeHead(200).end();
      return;
    }
    modelRequests++;
    res.writeHead(401, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ error: { message: 'Invalid test key', type: 'invalid_request_error' } }));
  });
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  t.after(() => { server.close(); });
  const address = server.address();
  assert(address && typeof address !== 'string');
  const host = `http://127.0.0.1:${address.port}`;

  const demo = spawn(process.execPath, ['--import', 'tsx', 'agent-streaming.ts'], {
    cwd: __dirname,
    env: {
      ...process.env,
      OPENAI_API_KEY: 'fixture',
      OPENAI_BASE_URL: host + '/v1',
      TRACEROOT_API_KEY: 'fixture',
      TRACEROOT_HOST_URL: host,
    },
    timeout: 15000,
  });
  let stderr = '';
  demo.stderr.on('data', (chunk) => {
    stderr += chunk;
  });
  const [exitCode] = await once(demo, 'close');
  assert.match(stderr, /Invalid test key/);
  assert.equal(modelRequests, 1);
  assert.ok(exported, 'TraceRoot never received the failed trace');
  assert.equal(exitCode, 1);
});
