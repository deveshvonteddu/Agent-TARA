const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),ts=require('typescript');
test('simulation buttons render and execute next action from backend state', async()=>{
 const state=[],refs=[];let cursor=0,refCursor=0;const calls=[];
 const snapshot={domain:'water',step:4,is_running:false,scenario:{id:'nominal_water',name:'Nominal'},state:{valve_status:'OPEN',pump_rpm:1700,pump_throttled:false},presentation:{timeline:[]}};
 const react={createElement:(type,props,...children)=>({type,props,children}),useState(initial){const i=cursor++;if(!(i in state))state[i]=initial;return [state[i],v=>state[i]=v]},useEffect(){},useRef(v){const i=refCursor++;return refs[i]??(refs[i]={current:v})}};
 const api={async controlSimulation(action,value){calls.push([action,value]);snapshot.state={...snapshot.state};if(action==='close_valve')snapshot.state.valve_status='CLOSED';if(action==='open_valve')snapshot.state.valve_status='OPEN';if(action==='throttle_pump'){snapshot.state.pump_throttled=true;snapshot.state.pump_rpm=600}if(action==='restore_pump'){snapshot.state.pump_throttled=false;snapshot.state.pump_rpm=1700}return {...snapshot}}};
 const exports={};vm.runInNewContext(ts.transpileModule(fs.readFileSync('src/pages/SimulationsPage.tsx','utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.React,esModuleInterop:true}}).outputText,{exports,console,require:n=>n==='react'?react:n==='../services/api'?{api}:new Proxy({},{get:(_,k)=>k})});
 const render=()=>{cursor=refCursor=0;return exports.SimulationsPage()};render();state[4]=snapshot;state[8]=false;
 const text=n=>n==null?'':Array.isArray(n)?n.map(text).join(''):typeof n==='object'?text(n.children):String(n);
 function find(n,label){if(!n)return;if(Array.isArray(n)){for(const x of n){const b=find(x,label);if(b)return b}}else if(typeof n==='object'){if(n.type==='button'&&text(n).trim()===label)return n;return find(n.children,label)}}
 for(const label of ['Close Valve V2','Open Valve V2','Throttle PU1','Restore PU1']){const button=find(render(),label);assert.ok(button,label);await button.props.onClick()}
 assert.deepEqual(calls,[['close_valve',undefined],['open_valve',undefined],['throttle_pump',600],['restore_pump',undefined]]);
 assert.ok(find(render(),'Throttle PU1'));assert.ok(find(render(),'Close Valve V2'));
});
