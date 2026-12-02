"""Read-only SQLite -> PostgreSQL migration assessment. There is NO apply mode."""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys

from sqlalchemy import MetaData, Table, create_engine, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool

EXPECTED = set('users assets water_telemetry electricity_telemetry findings finding_evidences risk_assessments remediation_actions verification_results vulnerability_records cisa_kev_records cve_cache audit_events report_records integration_statuses push_subscriptions push_alert_dispatches revoked_access_tokens dataset_records ml_model_records'.split())
SKIP = {
 'users': 'Preserve production accounts and credentials; account merge requires separate review.',
 'push_subscriptions': 'Local browser subscriptions are origin/account/key specific.',
 'revoked_access_tokens': 'Local authentication session state.',
 'cve_cache': 'Recomputable cache; do not import stale local cache.',
 'integration_statuses': 'Local connection history is not production connection health.',
 'report_records': 'Requires verified report-file transfer and destination path mapping.',
}

class UnsafePlan(Exception):
    pass


def validate_endpoints(source, target):
    path = Path(source).expanduser().resolve()
    if not path.is_file():
        raise UnsafePlan('Source must be an existing local SQLite file, not a connection URL.')
    with path.open('rb') as f:
        if f.read(16) != b'SQLite format 3\x00':
            raise UnsafePlan('Source is not SQLite.')
    try:
        url = make_url(target)
    except Exception:
        raise UnsafePlan('Target DATABASE_URL is invalid; connection details suppressed.') from None
    if url.get_backend_name() != 'postgresql' or not url.host or not url.database:
        raise UnsafePlan('Target must be an explicit PostgreSQL host/database. Reversed endpoints refused.')
    return path, url


def audit_manifest(rows):
    rows = sorted(rows, key=lambda r: r['sequence'])
    prev = '0' * 64
    for index, row in enumerate(rows, 1):
        timestamp = row['timestamp']
        if isinstance(timestamp, str):
            timestamp = dt.datetime.fromisoformat(timestamp)
        timestamp = timestamp.strftime('%Y-%m-%dT%H:%M:%SZ')
        material = f"{row['previous_hash']}|{row['sequence']}|{timestamp}|{row['event_type']}|{row['actor']}|{row['details_json']}"
        digest = hashlib.sha256(material.encode('utf-8')).hexdigest()
        if row['sequence'] != index or row['previous_hash'] != prev or row['event_hash'] != digest:
            raise UnsafePlan('Audit validation failed; no import may proceed.')
        prev = row['event_hash']
    # Fingerprint binds ALL original columns, including original timestamp representation.
    canonical = json.dumps(rows, sort_keys=True, ensure_ascii=False, separators=(',', ':'), default=str).encode('utf-8')
    return dict(source='local SQLite migration', events=len(rows),
                first_sequence=rows[0]['sequence'] if rows else None,
                last_sequence=rows[-1]['sequence'] if rows else None,
                first_hash=rows[0]['event_hash'] if rows else None,
                last_hash=rows[-1]['event_hash'] if rows else None,
                archive_sha256=hashlib.sha256(canonical).hexdigest(), verification='PASS',
                action='Independent historical archive only; NEVER insert source events into native audit_events',
                import_timestamp=None)


def equivalent(a, b):
    def norm(v):
        if isinstance(v, dt.datetime):
            return v.replace(tzinfo=None).isoformat(sep=' ')
        if isinstance(v, str):
            try:
                return dt.datetime.fromisoformat(v).replace(tzinfo=None).isoformat(sep=' ')
            except ValueError:
                pass
        return v
    return set(a) == set(b) and all(norm(a[k]) == norm(b[k]) for k in a)


def compare_rows(local, remote, pk, unique):
    indexed = {tuple(r[k] for k in pk): r for r in remote}
    inserts = identical = conflicts = remap = 0
    for row in local:
        key = tuple(row[k] for k in pk)
        if key in indexed:
            if equivalent(row, indexed[key]):
                identical += 1
            else:
                conflicts += 1
                remap += 1
            continue
        clash = any(all(row.get(k) is not None for k in cols) and
                    any(all(row.get(k) == r.get(k) for k in cols) for r in remote)
                    for cols in unique if cols)
        if clash:
            conflicts += 1
        else:
            inserts += 1
    return dict(proposed_inserts=inserts, identical_rows_skipped=identical,
                unexplained_collisions=conflicts, id_remapping_requires_review=remap,
                proposed_merges=0)


def inventory(path):
    with sqlite3.connect(path.as_uri()+'?mode=ro', uri=True) as db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        if names != EXPECTED:
            raise UnsafePlan('Source schema table set differs from reviewed inventory.')
        if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise UnsafePlan('SQLite integrity check failed.')
        foreign = list(db.execute('PRAGMA foreign_key_check'))
        if foreign:
            raise UnsafePlan('SQLite foreign-key validation failed.')
        records, schema = {}, {}
        for name in sorted(names):
            records[name] = [dict(r) for r in db.execute(f'SELECT * FROM "{name}"')]
            cols = [dict(r) for r in db.execute(f'PRAGMA table_info("{name}")')]
            schema[name] = dict(columns=cols, pk=[r['name'] for r in sorted(cols,key=lambda r:r['pk']) if r['pk']],
                                fks=[dict(r) for r in db.execute(f'PRAGMA foreign_key_list("{name}")')])
        return records, schema


def assess(path, url):
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    local, schema = inventory(path)
    manifest = audit_manifest(local['audit_events'])
    report = dict(mode='DRY RUN ONLY', source=dict(type='SQLite',path=str(path)),
                  target=dict(type='PostgreSQL',host=url.host,database=url.database),
                  tables={}, blockers=[], audit_plan=manifest, production_writes=0)
    # Server-enforced read-only mode is active BEFORE introspection or any SQL.
    # No .env loading, application imports, lifespan, create_all, setval or DDL.
    engine = create_engine(url, poolclass=NullPool, echo=False, hide_parameters=True,
                          connect_args={'connect_timeout':10, 'options':'-c default_transaction_read_only=on -c statement_timeout=15000'})
    try:
        with engine.connect().execution_options(isolation_level='REPEATABLE READ') as connection:
            with connection.begin():
                if connection.scalar(text('SHOW transaction_read_only')) != 'on':
                    raise UnsafePlan('PostgreSQL transaction is not read-only.')
                inspector = inspect(connection)
                present = set(inspector.get_table_names(schema='public'))
                missing = EXPECTED-present
                if missing:
                    raise UnsafePlan('Required production tables missing: '+', '.join(sorted(missing)))
                remote = {}
                for name in sorted(EXPECTED):
                    columns = inspector.get_columns(name,schema='public')
                    column_names = {c['name'] for c in columns}
                    if column_names != {c['name'] for c in schema[name]['columns']} or inspector.get_pk_constraint(name,schema='public')['constrained_columns'] != schema[name]['pk']:
                        report['blockers'].append(name+': incompatible columns/primary key')
                        continue
                    # Compare semantic types without relying on SQLite/PostgreSQL spelling.
                    for sc in schema[name]['columns']:
                        tc = next(c for c in columns if c['name']==sc['name'])
                        source_type=sc['type'].upper(); target_type=str(tc['type']).upper()
                        groups=[('INT',('INT',)),('VARCHAR',('VARCHAR',)),('TEXT',('TEXT',)),('FLOAT',('FLOAT','DOUBLE','REAL')),('BOOLEAN',('BOOLEAN',)),('DATETIME',('TIMESTAMP',))]
                        if not any(source_type.startswith(st) and any(target_type.startswith(tt) for tt in targets) for st,targets in groups):
                            report['blockers'].append(name+': incompatible column type '+sc['name'])
                    target_fks={(tuple(f['constrained_columns']),f['referred_table'],tuple(f['referred_columns'])) for f in inspector.get_foreign_keys(name,schema='public')}
                    for fk in schema[name]['fks']:
                        if ((fk['from'],),fk['table'],(fk['to'],)) not in target_fks:
                            report['blockers'].append(name+': foreign-key schema mismatch')
                    table=Table(name,MetaData(),schema='public',autoload_with=connection)
                    remote[name]=[dict(r) for r in connection.execute(select(table)).mappings()]
                    unique=[u['column_names'] for u in inspector.get_unique_constraints(name,schema='public')]
                    unique += [u['column_names'] for u in inspector.get_indexes(name,schema='public') if u.get('unique')]
                    result=compare_rows(local[name],remote[name],schema[name]['pk'],unique)
                    result.update(local_count=len(local[name]),production_count=len(remote[name]))
                    if name in SKIP or name=='audit_events':
                        result.update(proposed_inserts=0,proposed_merges=0,proposed_skips=len(local[name]),
                                      reason=SKIP.get(name,'Independent archive required; native production chain preserved'),
                                      unexplained_collisions=0,id_remapping_requires_review=0)
                    elif result['unexplained_collisions']:
                        report['blockers'].append(name+': key/content conflicts require explicit mapping or merge decisions')
                    sequences=[]
                    for col in columns:
                        sequence=connection.scalar(text('SELECT pg_get_serial_sequence(:table_name,:column_name)'),{'table_name':'public.'+name,'column_name':col['name']})
                        if sequence:
                            sequences.append(dict(column=col['name'],sequence=sequence,action='Future authorized import must coordinate sequence advancement with concurrent writers; no setval executed.'))
                    result['sequence_implications']=sequences
                    report['tables'][name]=result
                if set(remote)==EXPECTED:
                    report['production_audit_validation']=audit_manifest(remote['audit_events'])['verification']
                    for name in EXPECTED:
                        for fk in schema[name]['fks']:
                            ids={r[fk['to']] for r in remote[fk['table']]}
                            if any(r[fk['from']] is not None and r[fk['from']] not in ids for r in remote[name]):
                                report['blockers'].append(name+': production foreign-key violation')
                    # References not declared as SQL foreign keys also matter.
                    asset_ids={r['id'] for r in local['assets']}
                    if any(r['device_id'] not in asset_ids for r in local['water_telemetry']):
                        report['blockers'].append('Water device references require explicit historical mapping')
                report['blockers'].append('Historical archive schema/import implementation and evidence-reference/report-file mapping require review before any future write tool.')
                report['write_authorized']=False
    finally:
        engine.dispose()
    if hashlib.sha256(path.read_bytes()).hexdigest()!=before:
        raise UnsafePlan('Source changed during preflight; discard this plan and repeat on the retained backup.')
    report['source_sha256']=before
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-sqlite',required=True)
    parser.add_argument('--dry-run',required=True,action='store_true')
    args=parser.parse_args()
    try:
        path,url=validate_endpoints(args.source_sqlite,os.environ.get('DATABASE_URL',''))
        report=assess(path,url)
        print(json.dumps(report,indent=2))
        return 2 if report['blockers'] else 0
    except UnsafePlan as e:
        print(json.dumps({'status':'REFUSED','reason':str(e),'production_writes':0}))
        return 2
    except Exception:
        # DB driver exceptions can contain connection strings, credentials or row values.
        print(json.dumps({'status':'REFUSED','reason':'Connection/schema inspection failed; sensitive exception details suppressed. Check private configuration, driver and network access.','production_writes':0}))
        return 2

if __name__=='__main__':
    raise SystemExit(main())
