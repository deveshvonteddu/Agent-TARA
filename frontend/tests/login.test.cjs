const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require('typescript');

function fixture() {
  const state = [], calls = [], stored = new Map();
  let cursor = 0;
  const react = {
    createElement(type, props, ...children) { return { type, props: props || {}, children }; },
    useState(initial) {
      const index = cursor++;
      if (!(index in state)) state[index] = initial;
      return [state[index], value => { state[index] = value; }];
    },
  };
  const code = ts.transpileModule(fs.readFileSync(path.join(__dirname, '../src/pages/LoginPage.tsx'), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.React,
      target: ts.ScriptTarget.ES2022, esModuleInterop: true },
  }).outputText;
  const exports = {};
  const imports = {
    react,
    'react-router-dom': { useNavigate: () => route => calls.push(['navigate', route]) },
    'lucide-react': {},
    '../services/api': { api: { async login(username, password) {
      calls.push(['login', username, password]);
      return { access_token: 'controlled-token', user: { username } };
    } } },
  };
  vm.runInNewContext(code, { exports, localStorage: { setItem: (k, v) => stored.set(k, v) },
    require(name) { assert.ok(name in imports); return imports[name]; } });
  function render() { cursor = 0; return exports.LoginPage(); }
  function nodes(node) { return !node || typeof node !== 'object' ? [] : [node, ...node.children.flat(Infinity).flatMap(nodes)]; }
  return { render, nodes, calls, stored };
}

test('login requires user-entered credentials and does not advertise a default administrator account', () => {
  const f = fixture();
  const tree = f.render();
  const inputs = f.nodes(tree).filter(n => n.type === 'input');
  assert.equal(inputs.length, 2);
  assert.ok(inputs.every(n => n.props.value === ''), 'Login must not prefill shipped credentials');
  assert.ok(!JSON.stringify(tree).includes('Initial Administrator Account'));
  assert.equal(f.calls.length, 0);
});

test('explicit login still submits entered credentials and stores the authenticated session', async () => {
  const f = fixture();
  let tree = f.render();
  const inputs = f.nodes(tree).filter(n => n.type === 'input');
  inputs[0].props.onChange({ target: { value: 'controlled-user' } });
  inputs[1].props.onChange({ target: { value: 'controlled-test-password' } });
  tree = f.render();
  let prevented = false;
  await f.nodes(tree).find(n => n.type === 'form').props.onSubmit({ preventDefault() { prevented = true; } });
  assert.ok(prevented);
  assert.deepEqual(f.calls, [['login', 'controlled-user', 'controlled-test-password'], ['navigate', '/']]);
  assert.equal(f.stored.get('tara_token'), 'controlled-token');
  assert.deepEqual(JSON.parse(f.stored.get('tara_user')), { username: 'controlled-user' });
});
