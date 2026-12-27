import { test } from 'node:test';
import assert from 'node:assert/strict';
import { ApiError, api, request, serverOrigin } from '../src/api.ts';

test('only accepts a bare HTTPS remote origin; browser preview may be local', () => {
  assert.equal(serverOrigin(' https://cloud.example:8443/ ', true), 'https://cloud.example:8443');
  assert.equal(serverOrigin('', false), '');
  for (const input of ['', 'http://example.com', 'https://user:password@example.com', 'https://example.com/path', 'https://example.com/?x=y', 'https://example.com/#x']) {
    assert.throws(() => serverOrigin(input, true));
  }
});

test('uses the selected space, bearer session, and server model in send', async context => {
  const fetch = context.mock.method(globalThis, 'fetch', async () => new Response(JSON.stringify({ workspace: { id: 'abc' }, messages: [], active: null }), { status: 202 }));
  const client = api({ origin: 'https://cloud.example', token: 'fixture-token', user: { id: 'test', username: 'qa' } });
  await client.send('abc', 'A test message', 'qa-model', ['writer', 'analyst']);
  const [url, options] = fetch.mock.calls[0].arguments;
  assert.equal(url, 'https://cloud.example/api/workspaces/abc/send');
  assert.equal(options.headers.Authorization, 'Bearer fixture-token');
  assert.equal(options.redirect, 'error');
  assert.deepEqual(JSON.parse(options.body), { prompt: 'A test message', model: 'qa-model', roles: ['writer', 'analyst'] });
});

test('returns the server error including expired session status', async context => {
  context.mock.method(globalThis, 'fetch', async () => new Response(JSON.stringify({ error: 'Sign in to continue' }), { status: 401 }));
  await assert.rejects(request('', '/api/me', 'expired'), error => error instanceof ApiError && error.status === 401 && error.message === 'Sign in to continue');
});

test('classifies the network failure without losing the prompt', async context => {
  context.mock.method(globalThis, 'fetch', async () => { throw new TypeError('Disconnected'); });
  await assert.rejects(request('', '/api/workspaces', 'token'), error => error instanceof ApiError && error.status === 0);
});
