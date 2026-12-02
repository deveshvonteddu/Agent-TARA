"""Real PostgreSQL migration integration tests. Uses a NEW disposable local cluster only."""
import importlib.util
import os
from pathlib import Path
import socket
import subprocess
import sys
import pytest
from sqlalchemy import create_engine, select, text

SCRIPTS=Path(__file__).parents[1]/'scripts'
sys.path.insert(0,str(SCRIPTS))
import migrate_local_to_neon as migration

@pytest.fixture(scope='module')
def pg(tmp_path_factory):
    binary=os.environ.get('TARA_TEST_PG_BIN')
    if not binary:
        pytest.skip('Explicit local PostgreSQL binary directory required; never use DATABASE_URL for integration tests.')
    root=tmp_path_factory.mktemp('migration-postgres');data=root/'data'
    with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    run=lambda args:subprocess.run(args,capture_output=True,text=True,timeout=90)
    result=run([str(Path(binary)/'initdb.exe'),'-D',str(data),'-U','tara_migration_test','-A','trust','--encoding=UTF8','--no-locale'])
    assert result.returncode==0,'Disposable local PostgreSQL initialization failed.'
    ctl=str(Path(binary)/'pg_ctl.exe')
    result=run([ctl,'-D',str(data),'-l',str(root/'postgres.log'),'-o',f'-h 127.0.0.1 -p {port}','-w','start'])
    assert result.returncode==0,'Disposable local PostgreSQL startup failed.'
    try:yield f'postgresql+psycopg://tara_migration_test@127.0.0.1:{port}/postgres'
    finally:run([ctl,'-D',str(data),'-m','fast','-w','stop'])

@pytest.fixture
def databases(pg,tmp_path,monkeypatch):
    # Only disposable local test databases; never app startup/lifespan.
    monkeypatch.setenv('ENVIRONMENT','test');monkeypatch.setenv('DATABASE_URL','sqlite:///:memory:')
    from app.database.session import Base
    from app.models.models import Asset,User,Finding,WaterTelemetry,FindingEvidence,RiskAssessment,RemediationAction,VerificationResult,AuditEvent
    import datetime as dt
    import hashlib,json
    from app.core.security import hash_password,verify_password
    target=create_engine(pg)
    # Per-test PostgreSQL schema cleanup is ONLY on this fresh isolated test cluster.
    with target.begin() as c:
        c.execute(text('DROP SCHEMA public CASCADE'));c.execute(text('CREATE SCHEMA public'))
    Base.metadata.create_all(target)
    source=tmp_path/'source.db';local=create_engine('sqlite:///'+source.as_posix());Base.metadata.create_all(local)
    now=dt.datetime(2026,1,1,tzinfo=dt.timezone.utc)
    asset=dict(id='W1',name='Fixture water',asset_type='Sensor',domain='Water',manufacturer='Fixture',product_model='Fixture',software_version='1')
    finding=dict(id='F1',title='Fixture',description='Fixture',category='Telemetry Anomaly',severity='High',detection_method='Fixture',source='Fixture',recommended_mitigation='Inspect',verification_method='Unsupported',asset_id='W1')
    def audit(actor):
        payload='{"fixture": true}';raw='0'*64+'|1|2026-01-01T00:00:00Z|TEST|'+actor+'|'+payload
        return dict(id=1,sequence=1,previous_hash='0'*64,event_hash=hashlib.sha256(raw.encode()).hexdigest(),timestamp=now,event_type='TEST',actor=actor,details_json=payload)
    secret_hash=hash_password('private fixture password')
    with target.begin() as c:
        c.execute(User.__table__.insert(),dict(username='production-admin',email='production@example.invalid',hashed_password=secret_hash,role='Administrator',is_active=True))
        c.execute(AuditEvent.__table__.insert(),audit('production'))
        c.execute(WaterTelemetry.__table__.insert(),dict(id=1,device_id='PROD',timestamp=now,sequence_number=1,water_level_cm=120,flow_rate_lpm=25))
        c.execute(Asset.__table__.insert(),{**asset,'id':'PROD'})
    with local.begin() as c:
        c.execute(User.__table__.insert(),dict(username='local-admin',email='local@example.invalid',hashed_password='never-copy',role='Administrator'))
        c.execute(Asset.__table__.insert(),asset)
        c.execute(Finding.__table__.insert(),finding)
        c.execute(WaterTelemetry.__table__.insert(),dict(id=1,device_id='W1',timestamp=now,sequence_number=1,water_level_cm=230,flow_rate_lpm=25))
        c.execute(FindingEvidence.__table__.insert(),dict(finding_id='F1',evidence_type='Telemetry Reading',details='Source record 1',raw_payload=json.dumps({'table':'water_telemetry','record_id':1})))
        c.execute(RiskAssessment.__table__.insert(),dict(finding_id='F1',impact_score=78,exposure_score=50,exploitation_score=65,criticality_score=80,difficulty_score=40,total_risk_score=64.9,severity_label='High',rationale='Fixture'))
        c.execute(RemediationAction.__table__.insert(),dict(id='R1',finding_id='F1',action_type='Inspect',description='Fixture'))
        c.execute(VerificationResult.__table__.insert(),dict(remediation_id='R1',finding_id='F1',verification_method='Unsupported',passed=False,verification_evidence='Fixture',verified_by='local-admin'))
        c.execute(AuditEvent.__table__.insert(),audit('local'))
    local.dispose()
    yield source,pg,target,tmp_path,secret_hash
    target.dispose()

def test_postgres_dry_run_apply_archive_sequences_and_idempotency(databases):
    source,url,engine,root,secret_hash=databases
    import hashlib,json
    before=hashlib.sha256(source.read_bytes()).hexdigest()
    plan=migration.run(source,url,report_root=root)
    assert plan['tables']['water_telemetry']['remapped_ids']==1
    with engine.connect() as c:
        assert not c.scalar(text("SELECT to_regclass('public.tara_migration_archives')"))
        assert c.scalar(text('SELECT count(*) FROM assets'))==1
    result=migration.run(source,url,True,plan['plan_sha256'],root)
    assert result['status']=='COMMITTED' and result['native_audit']=='PASS'
    with engine.begin() as c:
        assert c.scalar(text('SELECT hashed_password FROM users'))==secret_hash
        assert c.scalar(text('SELECT count(*) FROM users'))==1
        assert c.scalar(text('SELECT count(*) FROM audit_events'))==2
        assert c.scalar(text('SELECT count(*) FROM assets'))==2
        payload=json.loads(c.scalar(text('SELECT raw_payload FROM finding_evidences')))
        assert payload['record_id']==2
        assert c.scalar(text('SELECT nextval(pg_get_serial_sequence(\'water_telemetry\',\'id\'))'))>2
    assert migration.run(source,url,True,'irrelevant',root)['status']=='ALREADY IMPORTED'
    assert hashlib.sha256(source.read_bytes()).hexdigest()==before

def test_transaction_failure_rolls_back_archive_and_operational_rows(databases,monkeypatch):
    source,url,engine,root,_=databases
    plan=migration.run(source,url,report_root=root)
    def fail(*args):raise migration.UnsafePlan('Injected post-insert validation failure')
    monkeypatch.setattr(migration,'verify_archive',fail)
    with pytest.raises(migration.UnsafePlan):migration.run(source,url,True,plan['plan_sha256'],root)
    with engine.connect() as c:
        assert c.scalar(text('SELECT count(*) FROM assets'))==1
        assert c.scalar(text('SELECT count(*) FROM audit_events'))==1
        assert not c.scalar(text("SELECT to_regclass('public.tara_migration_archives')"))

def test_target_changed_after_dry_run_refused_without_writes(databases):
    source,url,engine,root,_=databases
    plan=migration.run(source,url,report_root=root)
    with engine.begin() as c:c.execute(text("UPDATE assets SET name='Changed by operator'"))
    with pytest.raises(migration.UnsafePlan,match='changed after dry run'):
        migration.run(source,url,True,plan['plan_sha256'],root)
    with engine.connect() as c:assert c.scalar(text('SELECT count(*) FROM assets'))==1

def test_string_id_collision_refuses_overwrite(databases):
    source,url,engine,root,_=databases
    with engine.begin() as c:
        c.execute(text("INSERT INTO assets(id,name,asset_type,domain,manufacturer,product_model,software_version) VALUES ('W1','Different','Sensor','Water','Fixture','Fixture','1')"))
    with pytest.raises(migration.UnsafePlan,match='Conflicting string ID'):
        migration.run(source,url,report_root=root)
