import sys
from pathlib import Path
import pytest
from sqlalchemy import MetaData,Table,Column,String,Integer,DateTime,Boolean,Float,Text
sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
import migrate_local_to_neon as m

def fixtures():
    from app.database.session import Base
    import app.models.models
    tables={n:Base.metadata.tables[n] for n in m.EXPECTED}
    schema={n:{'pk':[c.name for c in t.primary_key], 'fks':[{'from':fk.parent.name,'table':fk.column.table.name,'to':fk.column.name} for fk in t.foreign_keys]} for n,t in tables.items()}
    local={n:[] for n in tables};remote={n:[] for n in tables}
    def row(table_name,**overrides):
        result={c.name:None for c in tables[table_name].columns}
        result.update(overrides)
        return result
    asset=row('assets',id='A',name='Fixture',asset_type='Sensor',domain='Water',manufacturer='Fixture',product_model='Fixture',software_version='1')
    local['assets']=[asset]
    local['water_telemetry']=[row('water_telemetry',id=1,device_id='A',timestamp='2026-01-01 00:00:00',sequence_number=1,water_level_cm=123.0,flow_rate_lpm=25.0)]
    return local,remote,schema,tables,row

def test_numeric_collision_deterministic_and_relationship_preserved():
    local,remote,schema,tables,row=fixtures()
    remote['assets']=[m.converted(local['assets'][0],tables['assets'])]
    remote['water_telemetry']=[m.converted({**local['water_telemetry'][0],'sequence_number':2},tables['water_telemetry'])]
    inserts,maps,summary=m.plan(local,schema,tables,remote)
    assert maps['water_telemetry']=={'1':2}
    assert inserts['water_telemetry'][0]['device_id']=='A'
    assert summary['users']['insert']==0
    assert m.plan(local,schema,tables,remote)[1]==maps

def test_different_asset_content_never_overwritten():
    local,remote,schema,tables,row=fixtures()
    remote['assets']=[m.converted({**local['assets'][0],'name':'Different'},tables['assets'])]
    with pytest.raises(m.UnsafePlan,match='Conflicting string ID'):m.plan(local,schema,tables,remote)

def test_conflicting_telemetry_sequence_blocks_import():
    local,remote,schema,tables,row=fixtures()
    remote['assets']=[m.converted(local['assets'][0],tables['assets'])]
    remote['water_telemetry']=[m.converted({**local['water_telemetry'][0],'water_level_cm':999.0},tables['water_telemetry'])]
    with pytest.raises(m.UnsafePlan,match='Conflicting natural key'):m.plan(local,schema,tables,remote)

def test_unresolved_device_reference_refused():
    local,remote,schema,tables,row=fixtures();local['assets']=[]
    with pytest.raises(m.UnsafePlan,match='water device'):m.plan(local,schema,tables,remote)

def test_archive_encoding_retains_original_timestamp_and_payload_text():
    import json
    row={'timestamp':'2026-01-01 00:00:00.000000','details_json':'{ "x" : 1 }','actor':'original','sequence':1}
    assert json.loads(m.encode([row]))==[row]

def test_target_unique_constraint_conflict_is_detected_before_insertion():
    from sqlalchemy import UniqueConstraint
    table=Table('assets',MetaData(),Column('id',String,primary_key=True),Column('name',String),UniqueConstraint('name'))
    with pytest.raises(m.UnsafePlan,match='unique-key collision'):
        m.unique_keys({'assets':[{'id':'A','name':'Same'},{'id':'B','name':'Same'}]}, {'assets':table})
    m.unique_keys({'assets':[{'id':'A','name':None},{'id':'B','name':None}]}, {'assets':table})
