import hashlib
import importlib.util
import json
from pathlib import Path
import sqlite3
import pytest

spec=importlib.util.spec_from_file_location('preflight',Path(__file__).parents[1]/'scripts/migration_preflight.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

def event(seq=1,prev='0'*64):
    r=dict(id=1,sequence=seq,previous_hash=prev,timestamp='2026-01-01 00:00:00.000000',event_type='TEST',actor='fixture',details_json='{"a": 1}',ip_address='127.0.0.1')
    raw=f'{prev}|{seq}|2026-01-01T00:00:00Z|TEST|fixture|'+r['details_json']
    r['event_hash']=hashlib.sha256(raw.encode()).hexdigest()
    return r

def test_audit_preserves_original_values():
    rows=[event()]; before=json.dumps(rows)
    result=m.audit_manifest(rows)
    assert result['events']==1 and result['verification']=='PASS'
    assert json.dumps(rows)==before
    assert result['first_hash']==rows[0]['event_hash']

@pytest.mark.parametrize('field,value',[('details_json','changed'),('sequence',2),('previous_hash','x'),('event_hash','x')])
def test_corrupt_chain_refused(field,value):
    r=event();r[field]=value
    with pytest.raises(m.UnsafePlan):m.audit_manifest([r])

def test_conflicts_not_silent_merges():
    result=m.compare_rows([{'id':1,'name':'new'},{'id':2,'name':'existing'},{'id':3,'name':'safe'}],[{'id':1,'name':'existing'}],['id'],[['name']])
    assert result['unexplained_collisions']==2
    assert result['proposed_inserts']==1 and result['proposed_merges']==0
    assert m.compare_rows([{'id':1}],[{'id':1}],['id'],[])['identical_rows_skipped']==1

def test_source_and_target_direction(tmp_path):
    p=tmp_path/'source.db'
    with sqlite3.connect(p) as db:db.execute('CREATE TABLE fixture(id INTEGER PRIMARY KEY)')
    digest=hashlib.sha256(p.read_bytes()).hexdigest()
    with pytest.raises(m.UnsafePlan):m.validate_endpoints(p,'sqlite:///target.db')
    with pytest.raises(m.UnsafePlan):m.validate_endpoints('postgresql://user:secret@host/db','postgresql://user:secret@host/db')
    path,url=m.validate_endpoints(p,'postgresql://user:secret@host/db')
    assert url.get_backend_name()=='postgresql' and path==p
    assert hashlib.sha256(p.read_bytes()).hexdigest()==digest

def test_cli_requires_dry_run_and_suppresses_driver_secrets(monkeypatch,capsys):
    monkeypatch.setattr(m.sys,'argv',['preflight','--source-sqlite','fixture'])
    with pytest.raises(SystemExit):m.main()
    monkeypatch.setattr(m.sys,'argv',['preflight','--source-sqlite','fixture','--dry-run'])
    monkeypatch.setattr(m,'validate_endpoints',lambda *a:('source','target'))
    def fail(*args):raise RuntimeError('postgresql://user:PRIVATE_PASSWORD@host/db')
    monkeypatch.setattr(m,'assess',fail)
    assert m.main()==2
    assert 'PRIVATE_PASSWORD' not in capsys.readouterr().out

def test_target_connection_enforces_read_only_before_inspection(monkeypatch,tmp_path):
    p=tmp_path/'fixture';p.write_bytes(b'fixture')
    monkeypatch.setattr(m,'inventory',lambda p:({'audit_events':[]},{}))
    seen={}
    def create(url,**kwargs):
        seen.update(kwargs)
        raise RuntimeError('stop before any connection')
    monkeypatch.setattr(m,'create_engine',create)
    with pytest.raises(RuntimeError):m.assess(p,m.make_url('postgresql://user:secret@host/db'))
    assert 'default_transaction_read_only=on' in seen['connect_args']['options']
    assert seen['hide_parameters'] is True
