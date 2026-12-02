const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),ts=require('typescript');
function load(file,modules){const exports={};vm.runInNewContext(ts.transpileModule(fs.readFileSync(file,'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.React,esModuleInterop:true}}).outputText,{exports,console,Date,Number,setInterval:()=>1,clearInterval(){},require:n=>modules[n]||new Proxy({},{get:(_,k)=>k})});return exports;}
const react={createElement:(type,props,...children)=>({type,props,children})};
function nodes(n,type){if(!n)return [];if(Array.isArray(n))return n.flatMap(x=>nodes(x,type));if(typeof n!=='object')return [];return [...(n.type===type?[n]:[]),...nodes(n.children,type)];}
const text=n=>n==null?'':Array.isArray(n)?n.map(text).join(''):typeof n==='object'?text(n.children):String(n);
test('four history graphs use recorded measurements with correct units and no invented points',()=>{
 const {ElectricityHistory}=load('src/components/ElectricityHistory.tsx',{'react':react});
 const readings=[{timestamp:'2026-12-02T12:00:00Z',voltage:230,global_active_power:52,frequency_hz:50,global_intensity:232},{timestamp:'2026-12-02T12:00:01Z',voltage:178,global_active_power:53,frequency_hz:48.8,global_intensity:580}];
 const tree=ElectricityHistory({readings});
 assert.equal(nodes(tree,'LineChart').length,4);
 for(const chart of nodes(tree,'LineChart')){assert.equal(chart.props.data.length,2);assert.equal(chart.props.data[1].voltage,178);assert.equal(chart.props.data[1].frequency_hz,48.8);assert.equal(chart.props.data[1].global_intensity,580);}
 assert.deepEqual(nodes(tree,'Line').map(n=>n.props.name),['Active power (kW)','Feeder voltage (V)','Grid frequency (Hz)','Feeder current (A)']);
 assert.ok(nodes(tree,'Line').every(n=>n.props.connectNulls===false));
});
test('empty and legacy history do not manufacture frequency or chart points',()=>{
 const {ElectricityHistory}=load('src/components/ElectricityHistory.tsx',{'react':react});
 const empty=ElectricityHistory({readings:[]});assert.equal(nodes(empty,'LineChart').length,0);assert.match(text(empty),/No electricity telemetry yet/);
 const legacy=ElectricityHistory({readings:[{timestamp:'2026-12-02T12:00:00Z',global_active_power:0,voltage:0}]});
 assert.equal(nodes(legacy,'LineChart').length,2);assert.match(text(legacy),/No recorded grid frequency values/);
});
test('Electricity page loads persisted history, reverses newest-first results and refreshes without simulation actions',async()=>{
 const state=[],effects=[];let cursor=0,reads=0;
 const hooks={...react,useState(initial){const i=cursor++;if(!(i in state))state[i]=initial;return [state[i],v=>state[i]=v]},useEffect(fn){effects.push(fn)}};
 const rows=[{id:2,timestamp:'2026-12-02T12:00:01Z',global_active_power:53,voltage:178},{id:1,timestamp:'2026-12-02T12:00:00Z',global_active_power:52,voltage:230}];
 const api={async getElectricityTelemetry(){reads++;return rows},async getLiveGridTelemetry(){return {success:false}},async getElectricityConsumptionSummary(){return null},async getAssets(){return []}};
 const {ElectricityPage}=load('src/pages/ElectricityPage.tsx',{'react':hooks,'../services/api':{api},'../components/ElectricityHistory':{ElectricityHistory:'History'}});
 const render=()=>{cursor=0;return ElectricityPage()};render();effects[0]();await new Promise(r=>setImmediate(r));
 let tree=render();assert.deepEqual(Array.from(nodes(tree,'History')[0].props.readings,r=>r.id),[1,2]);assert.equal(rows[0].id,2);
 await nodes(tree,'button').find(n=>n.props?.title==='Refresh All Electricity Data').props.onClick();assert.equal(reads,2);
});
