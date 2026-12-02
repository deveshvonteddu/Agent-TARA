// Component event-handler tests with controlled browser APIs; no real push delivery.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require('typescript');

function load(relative, globals = {}, imports = {}) {
  // Vite supplies import.meta.env; this CommonJS VM supplies the same test boundary.
  const source = fs.readFileSync(path.join(__dirname, '..', relative), 'utf8').replaceAll('import.meta.env', '__viteEnv');
  const { outputText } = ts.transpileModule(source, { compilerOptions: {
    module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.React,
    target: ts.ScriptTarget.ES2022, esModuleInterop: true,
  } });
  const exports = {};
  vm.runInNewContext(outputText, { exports, Error, __viteEnv: {}, ...globals, require(name) {
    assert.ok(name in imports, `Unexpected import: ${name}`);
    return imports[name];
  } });
  return exports;
}

async function fixture(options = {}) {
  const state = [], effects = [], calls = [], rows = new Map();
  let cursor = 0, current, unsubscribeMode = 'success', removeError;
  const publicKey = Buffer.concat([Buffer.from([4]), Buffer.alloc(64, 7)]).toString('base64url');
  const react = {
    createElement(type, props, ...children) { return { type, props: props || {}, children }; },
    useState(initial) {
      const i = cursor++;
      if (!(i in state)) state[i] = typeof initial === 'function' ? initial() : initial;
      return [state[i], value => { state[i] = value; }];
    },
    useEffect(effect) { if (!effects.length) effects.push(effect); },
  };
  function subscription(endpoint) {
    return { endpoint, toJSON: () => ({ endpoint, keys: { p256dh: 'fixture', auth: 'fixture' } }),
      async unsubscribe() {
        calls.push('browser-unsubscribe');
        if (unsubscribeMode === 'throw') throw new Error('Browser unsubscribe failed');
        if (unsubscribeMode === 'retained') return false;
        current = null;
        return unsubscribeMode !== 'absent';
      } };
  }
  current = options.subscribed === false ? null : subscription('https://fcm.googleapis.com/wp/old:fixture');
  if (current) rows.set(current.endpoint, current.toJSON());
  const registration = { active: {}, pushManager: {
    async getSubscription() { return current; },
    async subscribe(options) {
      calls.push('subscribe');
      assert.equal(options.userVisibleOnly, true);
      assert.deepEqual(Buffer.from(options.applicationServerKey), Buffer.from(publicKey, 'base64url'));
      assert.equal(current, null);
      current = subscription('https://fcm.googleapis.com/wp/new:fixture');
      return current;
    },
  } };
  const api = {
    async pushConfig() { return { enabled: options.configured !== false, public_key: options.configured === false ? null : publicKey,
      registered_endpoint_hashes: current && options.registered !== false ? [require('node:crypto').createHash('sha256').update(current.endpoint).digest('hex')] : [] }; },
    async removePush(endpoint) {
      calls.push('server-delete');
      if (removeError) throw new Error(removeError);
      rows.delete(endpoint);
    },
    async registerPush(body) { calls.push('server-put'); rows.set(body.endpoint, body); },
  };
  const { SecurityAlerts } = load('src/pages/SecurityAlerts.tsx', {
    window: { isSecureContext: true, PushManager: {}, Notification: {}, setTimeout, clearTimeout },
    Notification: { permission: 'granted', async requestPermission() { calls.push('permission'); return 'granted'; } },
    navigator: { serviceWorker: { async getRegistration() { return registration; }, async register() { return registration; } } },
    atob: value => Buffer.from(value, 'base64').toString('binary'),
    TextEncoder,
    crypto: { subtle: { async digest(algorithm, bytes) {
      assert.equal(algorithm, 'SHA-256');
      const hash = require('node:crypto').createHash('sha256').update(bytes).digest();
      return hash.buffer.slice(hash.byteOffset, hash.byteOffset + hash.byteLength);
    } } },
  }, { react, '../services/api': { api } });
  function render() { cursor = 0; return SecurityAlerts(); }
  function nodes(node) { return !node || typeof node !== 'object' ? [] : [node, ...node.children.flat(Infinity).flatMap(nodes)]; }
  function text(node) { return node == null ? '' : typeof node !== 'object' ? String(node) : node.children.map(text).join(''); }
  function button(label) { return nodes(render()).find(n => n.type === 'button' && text(n) === label); }
  render(); effects[0]();
  await new Promise(resolve => setImmediate(resolve));
  return { calls, rows, button, text: () => text(render()),
    setUnsubscribe(mode) { unsubscribeMode = mode; }, setRemoveError(value) { removeError = value; } };
}

test('stale subscription: Disable -> Enable -> repeated Enable and Disable', async () => {
  const f = await fixture();
  assert.equal(f.calls.length, 0, 'mount must not request notification permission');
  const disable = f.button('Disable Security Alerts').props.onClick;
  await disable();
  assert.deepEqual(f.calls, ['server-delete', 'browser-unsubscribe']);
  assert.match(f.text(), /Not subscribed/);
  assert.equal(f.rows.size, 0);
  await disable(); // already absent is safe
  assert.equal(f.calls.length, 2);
  await f.button('Enable Security Alerts').props.onClick();
  assert.match(f.text(), /Security alerts enabled for this browser/);
  assert.equal(f.rows.size, 1);
  await f.button('Enable Security Alerts').props.onClick();
  assert.equal(f.calls.filter(c => c === 'subscribe').length, 1);
  assert.equal(f.rows.size, 1);
  await f.button('Disable Security Alerts').props.onClick();
  assert.equal(f.rows.size, 0);
  assert.match(f.text(), /Not subscribed/);
});

test('failed server removal retains subscription and allows retry', async () => {
  const f = await fixture();
  f.setRemoveError('Server unavailable');
  await f.button('Disable Security Alerts').props.onClick();
  assert.match(f.text(), /Server unavailable/);
  assert.ok(f.button('Disable Security Alerts'));
  assert.ok(!f.calls.includes('browser-unsubscribe'));
  f.setRemoveError(undefined);
  await f.button('Disable Security Alerts').props.onClick();
  assert.match(f.text(), /Not subscribed/);
});

test('browser retaining subscription must not be reported as disabled', async () => {
  const f = await fixture();
  f.setUnsubscribe('retained');
  await f.button('Disable Security Alerts').props.onClick();
  assert.ok(f.button('Disable Security Alerts'), 'retain Disable so local unsubscribe can be retried');
  assert.doesNotMatch(f.text(), /Security alerts disabled for this browser/);
  f.setUnsubscribe('success');
  await f.button('Disable Security Alerts').props.onClick();
  assert.match(f.text(), /Not subscribed/);
});

test('browser unsubscribe exception remains retryable after idempotent server deletion', async () => {
  const f = await fixture();
  f.setUnsubscribe('throw');
  await f.button('Disable Security Alerts').props.onClick();
  assert.equal(f.rows.size, 0);
  assert.match(f.text(), /Browser unsubscribe failed/);
  f.setUnsubscribe('success');
  await f.button('Disable Security Alerts').props.onClick();
  assert.match(f.text(), /Not subscribed/);
});

test('unsubscribe returning false is safe when the browser confirms it is already absent', async () => {
  const f = await fixture();
  f.setUnsubscribe('absent');
  await f.button('Disable Security Alerts').props.onClick();
  assert.match(f.text(), /Not subscribed/);
  assert.match(f.text(), /Security alerts disabled for this browser/);
  assert.equal(f.rows.size, 0);
});

test('API serializes DELETE as endpoint only and PUT as complete subscription', async () => {
  const requests = [];
  const { api } = load('src/services/api.ts', {
    localStorage: { getItem: () => 'fixture-token' },
    async fetch(url, options) {
      requests.push({ url, ...options });
      return { ok: true, status: 200, async json() { return {}; } };
    },
  });
  const endpoint = 'https://fcm.googleapis.com/wp/fixture:old';
  await api.removePush(endpoint);
  assert.equal(requests[0].method, 'DELETE');
  assert.deepEqual(JSON.parse(requests[0].body), { endpoint });
  assert.equal(requests[0].headers['Content-Type'], 'application/json');
  assert.equal(requests[0].headers.Authorization, 'Bearer fixture-token');
  const body = { endpoint, keys: { p256dh: 'fixture', auth: 'fixture' } };
  await api.registerPush(body);
  assert.deepEqual(JSON.parse(requests[1].body), body);
});

for (const configured of [false, true]) {
  for (const registered of [false, true]) {
    test(`server capability=${configured} and current account registration=${registered} are independent`, async () => {
      const f = await fixture({ configured, registered });
      assert.match(f.text(), configured ? /ServerConfigured/ : /ServerUnavailable/);
      assert.match(f.text(), registered ? /Registered for this account/ : /Not registered for this account/);
      assert.ok(f.button('Disable Security Alerts'));
      assert.equal(f.button('Enable Security Alerts').props.disabled, !configured);
      assert.equal(f.calls.length, 0);
    });
  }
}

test('no browser subscription is distinguished from permission already granted', async () => {
  const f = await fixture({ subscribed: false });
  assert.match(f.text(), /Browser permissiongranted/);
  assert.match(f.text(), /Not subscribed/);
  assert.equal(f.button('Disable Security Alerts'), undefined);
});
