const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require('typescript');
const root = path.join(__dirname, '..');
function load(file, imports = {}) {
  const exports = {};
  const code = ts.transpileModule(fs.readFileSync(path.join(root, file), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022,
      jsx: ts.JsxEmit.React, esModuleInterop: true },
  }).outputText;
  vm.runInNewContext(code, { exports, Error, console, require(name) {
    if (name in imports) return imports[name];
    if (name.startsWith('.')) return load(path.relative(root, path.resolve(root, path.dirname(file), name)) + '.ts', imports);
    throw new Error('Unexpected import ' + name);
  } });
  return exports;
}

test('Purdue grouping is exclusive and tracks inventory additions, moves and removals', () => {
  const { purdueLevel } = load('src/services/inventory.ts');
  const zones = ['Field Device Zone (L1)', 'Control Zone (L2)', 'Supervisory Zone (L3)',
    'Industrial DMZ (L3.5)', 'Enterprise (L4)', 'Level 0', 'Level 5', '', 'Unknown'];
  assert.deepEqual(zones.map(purdueLevel), ['Level 1 / 0', 'Level 2', 'Level 3', 'Level 3.5', 'Level 4', 'Level 1 / 0', 'Level 4', 'Unclassified', 'Unclassified']);
  let assets = [{ zone: zones[0] }, { zone: zones[1] }];
  const counts = () => assets.reduce((out, asset) => { const k = purdueLevel(asset.zone); out[k] = (out[k] || 0) + 1; return out; }, {});
  assert.deepEqual(counts(), { 'Level 1 / 0': 1, 'Level 2': 1 });
  assets.push({ zone: zones[2] });
  assets[0].zone = zones[1];
  assert.deepEqual(counts(), { 'Level 2': 2, 'Level 3': 1 });
  assets = assets.slice(1);
  assert.equal(Object.values(counts()).reduce((a, b) => a + b, 0), 2);
});

test('feature labels use the documented synthetic taxonomy and retain unknown identifiers', () => {
  const { featureLabel } = load('src/services/featureLabels.ts');
  assert.equal(featureLabel('F_PU5'), 'Dataset pump PU5 flow (F_PU5), L/s');
  assert.match(featureLabel('P_J280'), /J280 pressure.*P_J280/);
  assert.equal(featureLabel('unknown_channel'), 'unknown_channel (model feature identifier)');
  assert.match(featureLabel('global_active_power_kw'), /Active power, kW/);
});

test('Network page renders inventory counts rather than matching every level against the word Level', async () => {
  const state = [], effects = [];
  let cursor = 0;
  const react = {
    createElement(type, props, ...children) { return { type, props, children }; },
    useState(initial) { const i = cursor++; if (!(i in state)) state[i] = initial; return [state[i], v => { state[i] = v; }]; },
    useEffect(effect) { effects.push(effect); },
  };
  const api = { async getAssets() { return [
    { id: 'a', network_zone: 'Control Zone (L2)' }, { id: 'b', network_zone: 'Field Device Zone (L1)' },
    { id: 'c', network_zone: 'Control Zone (L2)' },
  ]; } };
  const { NetworkSecurityPage } = load('src/pages/NetworkSecurityPage.tsx', {
    react, 'lucide-react': new Proxy({}, { get: (_, key) => String(key) }), '../services/api': { api },
  });
  NetworkSecurityPage(); effects[0]();
  await new Promise(resolve => setImmediate(resolve));
  cursor = 0;
  const tree = NetworkSecurityPage();
  function text(n) { return n == null || n === false ? '' : Array.isArray(n) ? n.map(text).join('') : typeof n !== 'object' ? String(n) : n.children.map(text).join(''); }
  const rendered = text(tree);
  assert.match(rendered, /2 Assets Registered/);
  assert.match(rendered, /1 Assets Registered/);
  assert.match(rendered, /Inventory total: 3/);
  assert.doesNotMatch(rendered, /ENFORCED/);
});
