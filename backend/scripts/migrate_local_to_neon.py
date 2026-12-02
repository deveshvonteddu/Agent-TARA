"""One-time, fail-closed migration. No application startup and no credential logging."""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import sys
from sqlalchemy import (create_engine, inspect, MetaData, Table, Column, String, Text,
                        LargeBinary, Boolean, DateTime, Integer, ForeignKey, select, text, insert)
from sqlalchemy.pool import NullPool
from migration_preflight import EXPECTED, UnsafePlan, inventory, validate_endpoints, audit_manifest

ORDER = ['assets','vulnerability_records','water_telemetry','electricity_telemetry',
         'findings','finding_evidences','risk_assessments','remediation_actions','verification_results','push_alert_dispatches']
SKIPS = {
 'users':'Keep production accounts/passwords unchanged. Historical actor names remain provenance only.',
 'push_subscriptions':'Local origin/VAPID/account subscription; excluded.',
 'revoked_access_tokens':'Local sessions; excluded.',
 'cve_cache':'Stale/recomputable local cache; excluded.',
 'integration_statuses':'Local connectivity/snapshot status; excluded.',
 'report_records':'Archive metadata and available report bytes; do not create broken Render filesystem links.',
 'cisa_kev_records':'Archive local catalog as historical evidence; preserve production authoritative synchronization.',
 'dataset_records':'Environment-specific dataset paths; must be empty for this migration.',
 'ml_model_records':'Environment-specific model paths; must be empty for this migration.',
 'audit_events':'Preserved losslessly in independent archive; never spliced into native chain.'}
ARCHIVE='tara_migration_archives'
FILES='tara_migration_files'

def encode(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'),default=lambda v:v.isoformat() if isinstance(v,dt.datetime) else str(v)).encode('utf-8')

def digest(value): return hashlib.sha256(encode(value)).hexdigest()

def normalize(value):
    if isinstance(value,dt.datetime):
        return value.replace(tzinfo=dt.timezone.utc) if value.tzinfo is None else value.astimezone(dt.timezone.utc)
    return value

def converted(row,table):
    result=dict(row)
    for col in table.columns:
        v=result[col.name]
        if v is not None and isinstance(col.type,DateTime):
            result[col.name]=normalize(dt.datetime.fromisoformat(v) if isinstance(v,str) else v)
        elif v is not None and isinstance(col.type,Boolean):
            if v not in (True,False,0,1):raise UnsafePlan('Invalid source boolean.')
            result[col.name]=bool(v)
        if result[col.name] is None and not col.nullable and not col.primary_key:
            raise UnsafePlan('Required source value is missing in '+table.name)
        if isinstance(col.type,String) and col.type.length and isinstance(v,str) and len(v)>col.type.length:
            raise UnsafePlan('Source exceeds target column length in '+table.name)
    return result

def same(a,b,exclude=()):
    return all(normalize(a[k])==normalize(b[k]) for k in a if k not in exclude)

def archive_tables():
    metadata=MetaData(schema='public')
    archive=Table(ARCHIVE,metadata,Column('source_sha256',String(64),primary_key=True),
        Column('audit_bytes',LargeBinary,nullable=False),Column('audit_sha256',String(64),nullable=False),
        Column('historical_bytes',LargeBinary,nullable=False),Column('historical_sha256',String(64),nullable=False),
        Column('manifest_json',Text,nullable=False),Column('mapping_json',Text,nullable=False),
        Column('imported_at',DateTime(timezone=True),nullable=False))
    files=Table(FILES,metadata,Column('source_sha256',String(64),ForeignKey('public.'+ARCHIVE+'.source_sha256'),primary_key=True),
        Column('report_id',String(50),primary_key=True),Column('content',LargeBinary,nullable=False),
        Column('sha256',String(64),nullable=False))
    return metadata,archive,files

def read_target(connection,local_schema):
    inspector=inspect(connection)
    present=set(inspector.get_table_names(schema='public'))
    if not EXPECTED<=present:raise UnsafePlan('Required target tables are missing.')
    tables={};remote={}
    for name in sorted(EXPECTED):
        table=Table(name,MetaData(),schema='public',autoload_with=connection)
        if set(table.c.keys())!={c['name'] for c in local_schema[name]['columns']}:
            raise UnsafePlan('Incompatible columns in '+name)
        if [c.name for c in table.primary_key]!=local_schema[name]['pk']:
            raise UnsafePlan('Incompatible primary key in '+name)
        for sc in local_schema[name]['columns']:
            st=sc['type'].upper();tc=table.c[sc['name']]
            allowed={'INTEGER':'int','VARCHAR':'str','TEXT':'str','FLOAT':'float','BOOLEAN':'bool','DATETIME':'datetime'}
            group=next((v for k,v in allowed.items() if st.startswith(k)),None)
            try:targettype=tc.type.python_type.__name__
            except NotImplementedError:raise UnsafePlan('Unsupported target type in '+name)
            if group!=targettype:raise UnsafePlan('Incompatible type in '+name)
        fks={(tuple(x['constrained_columns']),x['referred_table'],tuple(x['referred_columns'])) for x in inspector.get_foreign_keys(name,schema='public')}
        for fk in local_schema[name]['fks']:
            if ((fk['from'],),fk['table'],(fk['to'],)) not in fks:raise UnsafePlan('Missing target foreign key in '+name)
        tables[name]=table
        remote[name]=[dict(r) for r in connection.execute(select(table).order_by(*table.primary_key)).mappings()]
    audit_manifest(remote['audit_events'])
    if not any(r['is_active'] and r['role']=='Administrator' for r in remote['users']):
        raise UnsafePlan('No active production administrator; migration refused.')
    return tables,remote

def relationships(rows,schema):
    for name,meta in schema.items():
        for fk in meta['fks']:
            ids={r[fk['to']] for r in rows[fk['table']]}
            if any(r[fk['from']] is not None and r[fk['from']] not in ids for r in rows[name]):
                raise UnsafePlan('Foreign-key inconsistency in '+name)
    findings={r['id'] for r in rows['findings']}
    assets={r['id'] for r in rows['assets']}
    if any(r['device_id'] not in assets for r in rows['water_telemetry']):raise UnsafePlan('Unresolved water device reference.')
    if any(r['finding_id'] not in findings for r in rows['verification_results']+rows['push_alert_dispatches']):raise UnsafePlan('Unresolved finding reference.')

def unique_keys(rows,tables):
    """Check target unique constraints during dry run, not just after INSERT."""
    from sqlalchemy import UniqueConstraint
    for name,table in tables.items():
        keys=[tuple(c.name for c in constraint.columns) for constraint in table.constraints if isinstance(constraint,UniqueConstraint)]
        keys += [tuple(c.name for c in index.columns) for index in table.indexes if index.unique]
        for columns in keys:
            seen=set()
            for row in rows[name]:
                key=tuple(row[c] for c in columns)
                if any(value is None for value in key):continue
                if key in seen:raise UnsafePlan('Unexplained unique-key collision in '+name)
                seen.add(key)

def plan(local,schema,tables,remote):
    relationships(local,schema);relationships(remote,schema)
    if local['dataset_records'] or local['ml_model_records']:raise UnsafePlan('Nonempty environment-specific model/dataset registry requires review.')
    maps={};inserts={};summary={}
    for name in ORDER:
        table=tables[name];pk=schema[name]['pk'][0]
        existing=list(remote[name]);byid={r[pk]:r for r in existing}
        maps[name]={};inserts[name]=[];matched=0
        numeric=isinstance(table.c[pk].type,Integer)
        nextid=max([r[pk] for r in existing]+[r[pk] for r in local[name]]+[0])+1 if numeric else None
        for source in sorted(local[name],key=lambda r:r[pk]):
            row=converted(source,table);old=row[pk]
            for fk in schema[name]['fks']:
                v=row[fk['from']]
                if v is not None and fk['table'] in maps:row[fk['from']]=maps[fk['table']][str(v)]
            if name in ('verification_results','push_alert_dispatches'):
                row['finding_id']=maps['findings'][str(row['finding_id'])]
            if name=='finding_evidences' and row['raw_payload']:
                try:payload=json.loads(row['raw_payload'])
                except ValueError:raise UnsafePlan('Unstructured evidence payload requires manual provenance review.')
                if isinstance(payload,dict) and 'record_id' in payload:
                    source_table=payload.get('table')
                    if source_table not in ('water_telemetry','electricity_telemetry'):raise UnsafePlan('Unknown telemetry evidence reference.')
                    old_record=payload['record_id'];new_record=maps[source_table].get(str(old_record))
                    if new_record is None:raise UnsafePlan('Missing telemetry evidence record.')
                    if new_record!=old_record:
                        # Original payload and prose remain available in the immutable source archive.
                        payload['record_id']=new_record
                        row['raw_payload']=json.dumps(payload,sort_keys=True)
                        row['details'] += f' [Imported source record {old_record}; target record {new_record}. Original evidence retained in migration archive.]'
            natural=('cve_id',) if name=='vulnerability_records' else ('finding_id',) if name=='risk_assessments' else ('device_id','sequence_number') if name=='water_telemetry' else ()
            candidate=next((r for r in existing if natural and all(row[k]==r[k] for k in natural)),None)
            if candidate is not None:
                if name!='vulnerability_records' and not same(row,candidate,exclude=(pk,)):
                    raise UnsafePlan('Conflicting natural key in '+name+'; existing data will not be overwritten.')
                maps[name][str(old)]=candidate[pk];matched+=1;continue
            candidate=byid.get(old)
            if candidate is not None:
                if same(row,candidate):maps[name][str(old)]=old;matched+=1;continue
                if not numeric:raise UnsafePlan('Conflicting string ID in '+name+'; explicit decision required.')
                row[pk]=nextid;nextid+=1
            maps[name][str(old)]=row[pk];inserts[name].append(row);existing.append(row);byid[row[pk]]=row
        summary[name]=dict(local=len(local[name]),before=len(remote[name]),insert=len(inserts[name]),merge_preserving_production=matched,
                           remapped_ids=sum(str(k)!=str(v) for k,v in maps[name].items()))
    combined={name:remote[name]+inserts.get(name,[]) for name in EXPECTED}
    relationships(combined,schema)
    unique_keys(combined,tables)
    for name,reason in SKIPS.items():summary[name]=dict(local=len(local[name]),before=len(remote[name]),insert=0,skip=len(local[name]),reason=reason)
    return inserts,maps,summary

def verify_archive(connection,archive,files,source_hash):
    row=connection.execute(select(archive).where(archive.c.source_sha256==source_hash)).mappings().one()
    for column,hashcol in [('audit_bytes','audit_sha256'),('historical_bytes','historical_sha256')]:
        if hashlib.sha256(row[column]).hexdigest()!=row[hashcol]:raise UnsafePlan('Historical archive fingerprint mismatch.')
    manifest=audit_manifest(json.loads(row['audit_bytes']))
    if manifest['archive_sha256']!=json.loads(row['manifest_json'])['archive_sha256']:raise UnsafePlan('Historical chain manifest mismatch.')
    for f in connection.execute(select(files).where(files.c.source_sha256==source_hash)).mappings():
        if hashlib.sha256(f['content']).hexdigest()!=f['sha256']:raise UnsafePlan('Archived report file mismatch.')
    return manifest

def sequence_fixes(connection,tables):
    fixes=[]
    for name,table in tables.items():
        for col in table.primary_key:
            if not isinstance(col.type,Integer):continue
            seq=connection.scalar(text('SELECT pg_get_serial_sequence(:t,:c)'),{'t':'public.'+name,'c':col.name})
            if seq is None:raise UnsafePlan('Integer primary key lacks a PostgreSQL sequence: '+name)
            # Get server-resolved identifiers, then quote them; never interpolate untrusted names.
            parts=connection.execute(text('SELECT n.nspname,c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE c.oid=CAST(:s AS regclass)'),{'s':seq}).one()
            quote=connection.dialect.identifier_preparer.quote
            ident='.'.join(quote(p) for p in parts)
            last=connection.scalar(text('SELECT last_value FROM '+ident))
            maxid=connection.scalar(select(__import__('sqlalchemy').func.max(col))) or 0
            fixes.append((ident,max(maxid+1,last+1)))
    return fixes

def run(source,target,apply=False,expected_plan=None,report_root=None):
    path,url=validate_endpoints(source,target)
    if url.drivername=="postgresql":url=url.set(drivername="postgresql+psycopg")
    source_hash=hashlib.sha256(path.read_bytes()).hexdigest()
    local,schema=inventory(path);manifest=audit_manifest(local['audit_events'])
    historical={name:local[name] for name in ORDER+['cisa_kev_records','report_records']}
    audit_bytes=encode(sorted(local['audit_events'],key=lambda r:r['sequence']))
    historical_bytes=encode(historical)
    metadata,archive,files=archive_tables()
    options='-c lock_timeout=5000 -c statement_timeout=30000 -c timezone=UTC'
    if not apply:options+=' -c default_transaction_read_only=on'
    engine=create_engine(url,poolclass=NullPool,echo=False,hide_parameters=True,connect_args={'connect_timeout':10,'options':options})
    report=dict(source={'type':'SQLite','path':str(path),'sha256':source_hash},target={'type':'PostgreSQL','host':url.host,'database':url.database},mode='APPLY' if apply else 'DRY RUN',audit=manifest)
    try:
        with engine.connect() as connection:
            if not apply:
                connection=connection.execution_options(isolation_level='REPEATABLE READ')
            with connection.begin():
                if apply:
                    # ACCESS EXCLUSIVE also waits for preexisting audit readers/writers;
                    # subsequent audit readers see the new chain only after commit.
                    if not connection.scalar(text('SELECT pg_try_advisory_xact_lock(842719630)')):raise UnsafePlan('Another migration is active.')
                    connection.execute(text('LOCK TABLE '+','.join('public."'+n+'"' for n in sorted(EXPECTED))+' IN ACCESS EXCLUSIVE MODE'))
                elif connection.scalar(text('SHOW transaction_read_only'))!='on':raise UnsafePlan('Dry run is not read-only.')
                tables,remote=read_target(connection,schema)
                report['production_audit_before']='PASS'
                report['local_counts']={n:len(rows) for n,rows in local.items()}
                report['production_counts_before']={n:len(rows) for n,rows in remote.items()}
                present=set(inspect(connection).get_table_names(schema='public'))
                if ARCHIVE in present:
                    if FILES not in present:raise UnsafePlan('Incomplete archive schema.')
                    if connection.scalar(select(archive.c.source_sha256).where(archive.c.source_sha256==source_hash)):
                        verify_archive(connection,archive,files,source_hash)
                        report.update(status='ALREADY IMPORTED',inserted=0,counts={n:len(r) for n,r in remote.items()})
                        return report
                additions,maps,summary=plan(local,schema,tables,remote)
                report['tables']=summary;report['id_mappings']=maps
                report['sequence_correction']='Transactional ALTER SEQUENCE RESTART; never nontransactional setval.'
                # Bind approval to operational target state; native audit growth is independently revalidated under lock.
                plan_hash=digest({'source':source_hash,'target':{n:remote[n] for n in sorted(EXPECTED) if n!='audit_events'},'maps':maps})
                report['plan_sha256']=plan_hash
                report['historical_files']=[]
                documents=[]
                for record in local['report_records']:
                    p=Path(record['file_path']).resolve()
                    if report_root is None or not p.is_relative_to(Path(report_root).resolve()):raise UnsafePlan('Report file lies outside the authorized report directory.')
                    if not p.is_file():raise UnsafePlan('A local report file is missing; migration paused to preserve report evidence.')
                    content=p.read_bytes()
                    if not content.startswith(b'%PDF') or len(content)>20*1024*1024:raise UnsafePlan('Unsupported or oversized report file.')
                    documents.append(dict(source_sha256=source_hash,report_id=record['id'],content=content,sha256=hashlib.sha256(content).hexdigest()))
                    report['historical_files'].append({'report_id':record['id'],'bytes':len(content),'sha256':hashlib.sha256(content).hexdigest()})
                fixes=sequence_fixes(connection,tables)
                report['sequence_next_values']={identifier:value for identifier,value in fixes}
                report['foreign_keys']='PASS'
                report['unexplained_collisions']=0
                if hashlib.sha256(path.read_bytes()).hexdigest()!=source_hash:raise UnsafePlan('Source changed during planning.')
                if not apply:
                    report['status']='SAFE PLAN — APPLY STILL REVALIDATES';return report
                if not expected_plan or plan_hash!=expected_plan:raise UnsafePlan('Target/source changed after dry run. Repeat dry run; no writes performed.')
                before_users=digest(remote['users']);before_audit=list(remote['audit_events'])
                metadata.create_all(connection)  # Only the two new archive tables; transactional PostgreSQL DDL.
                for name in ORDER:
                    if additions[name]:connection.execute(insert(tables[name]),additions[name])
                imported=dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
                manifest['import_timestamp']=imported.isoformat()
                connection.execute(insert(archive),dict(source_sha256=source_hash,audit_bytes=audit_bytes,audit_sha256=hashlib.sha256(audit_bytes).hexdigest(),historical_bytes=historical_bytes,historical_sha256=hashlib.sha256(historical_bytes).hexdigest(),manifest_json=json.dumps(manifest),mapping_json=json.dumps(maps),imported_at=imported))
                if documents:connection.execute(insert(files),documents)
                previous=max(before_audit,key=lambda r:r['sequence']) if before_audit else None
                sequence=(previous['sequence']+1) if previous else 1
                prev=previous['event_hash'] if previous else '0'*64
                payload=json.dumps({'source':'local SQLite migration','source_sha256':source_hash,'archive':manifest,'insert_counts':{n:len(v) for n,v in additions.items()}},sort_keys=True)
                kind='HISTORICAL_AUDIT_CHAIN_IMPORTED';actor='system:migration'
                raw=f"{prev}|{sequence}|{imported.strftime('%Y-%m-%dT%H:%M:%SZ')}|{kind}|{actor}|{payload}"
                connection.execute(insert(tables['audit_events']),dict(id=max([r['id'] for r in before_audit]+[0])+1,sequence=sequence,previous_hash=prev,event_hash=hashlib.sha256(raw.encode()).hexdigest(),timestamp=imported,event_type=kind,actor=actor,ip_address='migration',details_json=payload))
                # PostgreSQL ALTER SEQUENCE RESTART rolls back if any validation fails.
                for identifier,nextval in sequence_fixes(connection,tables):connection.execute(text(f'ALTER SEQUENCE {identifier} RESTART WITH {int(nextval)}'))
                _,after=read_target(connection,schema);relationships(after,schema)
                if digest(after['users'])!=before_users:raise UnsafePlan('Production accounts changed unexpectedly.')
                if any(not any(same(r,a) for a in after['audit_events']) for r in before_audit):raise UnsafePlan('Existing audit event changed.')
                for name,records in additions.items():
                    if len(after[name])!=len(remote[name])+len(records):raise UnsafePlan('Post-import count mismatch.')
                    pk=schema[name]['pk'][0];indexed={r[pk]:r for r in after[name]}
                    if any(not same(r,indexed[r[pk]]) for r in records):raise UnsafePlan('Post-import content mismatch.')
                verify_archive(connection,archive,files,source_hash)
                if hashlib.sha256(path.read_bytes()).hexdigest()!=source_hash:raise UnsafePlan('Source changed during import; rolling back.')
                report.update(status='COMMITTED',after_counts={n:len(r) for n,r in after.items()},production_admin='UNCHANGED',native_audit='PASS',historical_audit='PASS')
            # Commit succeeded. A separate read confirms archive visibility.
            with connection.begin():verify_archive(connection,archive,files,source_hash)
        return report
    finally:engine.dispose()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source-sqlite',required=True);p.add_argument('--report-root',required=True)
    mode=p.add_mutually_exclusive_group(required=True);mode.add_argument('--dry-run',action='store_true');mode.add_argument('--apply',action='store_true')
    p.add_argument('--approved-plan');p.add_argument('--report',required=True)
    args=p.parse_args()
    try:
        result=run(args.source_sqlite,os.environ.get('DATABASE_URL',''),args.apply,args.approved_plan,args.report_root)
        Path(args.report).write_text(json.dumps(result,indent=2,default=str),encoding='utf-8')
        print(json.dumps(result,indent=2,default=str));return 0
    except UnsafePlan as e:
        print(json.dumps({'status':'REFUSED','reason':str(e)}));return 2
    except Exception:
        print(json.dumps({'status':'FAILED','reason':'Database/driver/file operation failed; details suppressed to protect credentials. A transaction not yet committed is rolled back. Check archive before retry if commit outcome is uncertain.'}));return 2

if __name__=='__main__':raise SystemExit(main())
