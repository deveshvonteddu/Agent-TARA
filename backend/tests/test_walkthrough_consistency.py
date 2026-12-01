"""Walkthrough reproductions and API regression tests, using disposable databases."""
import pytest
import json
from datetime import datetime, timezone
from app.services.ai_assistant import TaraAIAssistant
from app.models.models import Asset, WaterTelemetry, PushSubscription, User, ElectricityTelemetry, Finding, RiskAssessment
from test_release_workflows import runtime


def test_assistant_sector_counts_are_mutually_exclusive(runtime):
    _, _, sessions = runtime
    with sessions() as db:
        assistant = TaraAIAssistant()
        facts = assistant._gather_context(db, None, None, 'general')
        total = facts['registered_assets_count']
        assert sum(facts[k] for k in ('water_assets_count', 'electricity_assets_count', 'network_assets_count')) == total


def test_assistant_summaries_track_inventory_changes(runtime):
    _, _, sessions = runtime
    with sessions() as db:
        db.query(Asset).delete()
        for i, domain in enumerate(('Water', 'Electricity', 'IT/OT Network', 'Electricity')):
            db.add(Asset(id=f'INV-{i}', name='Fixture', asset_type='Sensor', domain=domain, criticality='High', manufacturer='Fixture', product_model='Fixture', software_version='1.0'))
        db.commit()
        assistant = TaraAIAssistant()
        facts = assistant._gather_context(db, None, None, 'general')
        assert (facts['water_assets_count'], facts['electricity_assets_count'], facts['network_assets_count']) == (1, 2, 1)
        assert facts['high_assets_count'] == 4
        db.get(Asset, 'INV-1').domain = 'Water'
        db.delete(db.get(Asset, 'INV-3'))
        db.commit()
        facts = assistant._gather_context(db, None, None, 'general')
        assert facts['registered_assets_count'] == 3
        assert (facts['water_assets_count'], facts['electricity_assets_count'], facts['network_assets_count']) == (2, 0, 1)


@pytest.mark.parametrize('available', [False, True])
def test_optional_lab_and_integration_status_agree(runtime, monkeypatch, available):
    from app.api import simulations, integrations
    result = {'available': available, 'url': 'http://127.0.0.1:8050', 'message': 'fixture online' if available else 'fixture offline'}
    monkeypatch.setattr(simulations, 'standalone_lab_status', lambda: result)
    monkeypatch.setattr(integrations, 'standalone_lab_status', lambda: result)
    client, headers, _ = runtime
    before = client.get('/api/simulations/state', headers=headers).json()
    assert client.get('/api/simulations/scenarios', headers=headers).json()['standalone_lab'] == result
    rows = client.get('/api/integrations/status', headers=headers).json()
    lab = next(row for row in rows if row['id'] == 'simulation_lab')
    assert lab['status'] == ('Reachable (local demo)' if available else 'Optional offline')
    assert lab['verification_scope'] == result['message']
    probe = client.post('/api/integrations/simulation_lab/test', headers=headers).json()
    assert probe['success'] is available
    assert client.get('/api/simulations/state', headers=headers).json() == before


@pytest.mark.parametrize('body,expected', [({'step': 0, 'scenarios': [], 'current_readings': {}}, True), ({'wrong': True}, False)])
def test_lab_probe_validates_readonly_response(monkeypatch, body, expected):
    from app.services import simulation_lab
    class Response:
        status = 200
        def read(self, limit): return json.dumps(body).encode()
        def __enter__(self): return self
        def __exit__(self, *args): pass
    class Opener:
        def open(self, req, timeout):
            assert req.full_url == 'http://127.0.0.1:8050/api/state'
            assert req.get_method() == 'GET' and timeout <= 0.5
            return Response()
    monkeypatch.setattr(simulation_lab, 'build_opener', lambda *args: Opener())
    assert simulation_lab.standalone_lab_status()['available'] is expected


def test_push_browser_registration_metadata_is_private_and_independent_of_configuration(runtime, monkeypatch):
    from app.api import push
    from app.core.security import create_access_token, compute_sha256_hash
    client, headers, sessions = runtime
    endpoint = 'https://fcm.googleapis.com/wp/fixture:private'
    with sessions() as db:
        user = db.query(User).filter_by(username='qa-user').one()
        db.add(PushSubscription(endpoint=endpoint, user_id=user.id, p256dh='never-return-this', auth='secret'))
        db.commit()
    monkeypatch.setattr(push, 'push_enabled', lambda: False)
    result = client.get('/api/push/subscription?include_subscription_status=true', headers=headers).json()
    assert result['enabled'] is False and result['public_key'] is None
    assert result['registered_endpoint_hashes'] == [compute_sha256_hash(endpoint)]
    assert endpoint not in json.dumps(result) and 'never-return-this' not in json.dumps(result)
    other = {'Authorization': 'Bearer ' + create_access_token({'sub': 'admin'})}
    assert client.get('/api/push/subscription?include_subscription_status=true', headers=other).json()['registered_endpoint_hashes'] == []
    assert client.get('/api/push/subscription?include_subscription_status=true').status_code == 401


def test_missing_vapid_file_is_never_created_by_configuration_check(tmp_path):
    from app.services.push_alerts import _configured_key
    missing = tmp_path / 'must-not-be-generated.pem'
    assert _configured_key('invalid-public', str(missing), 'mailto:fixture@example.invalid') is False
    assert not missing.exists()


def test_water_nominal_overflow_negative_delta_and_recovery(runtime):
    from test_release_workflows import ASSET
    client, headers, sessions = runtime
    asset = client.post('/api/assets', headers=headers, json=ASSET).json()
    for seq, level, expected in ((1, 130, False), (2, 231.5, True), (3, 130, True), (4, 130, False)):
        result = client.post('/api/telemetry/water', headers=headers, json={
            'device_id': asset['id'], 'timestamp': datetime.now(timezone.utc).isoformat(),
            'sequence_number': seq, 'water_level_cm': level, 'flow_rate_lpm': 25})
        assert result.status_code == 200, result.text
        assert result.json()['anomaly_flag'] is expected
    with sessions() as db:
        rows = db.query(WaterTelemetry).filter_by(device_id=asset['id']).order_by(WaterTelemetry.sequence_number).all()
        assert 'overflow' in rows[1].anomaly_details
        assert 'level delta' in rows[2].anomaly_details
        assert 'flow' not in rows[2].anomaly_details.lower()
        assert not rows[3].anomaly_flag
    status = client.get('/api/telemetry/water/status', headers=headers).json()
    limits = status['safe_envelope']
    assert limits['nominal_max_level_cm'] == 180 and limits['max_level_cm'] == 220
    assert limits['max_level_delta_cm_per_reading'] == 25


def test_real_finding_factor_provenance_and_historical_attribution(runtime):
    client, headers, sessions = runtime
    summary = client.get('/api/risk/summary', headers=headers)
    assert summary.status_code == 200 and 'metrics' in summary.json()
    assert client.post('/api/assessments/run', headers=headers).status_code == 200
    findings = client.get('/api/findings', headers=headers).json()
    hydraulic = next(f for f in findings if f['id'].startswith('FND-ANOM-'))
    detail = client.get('/api/risk/' + hydraulic['id'], headers=headers).json()
    assert detail['is_reconstructed'] is False
    assert detail['impact_score'] == 78
    assert 'not a retained assessment-time snapshot' in detail['provenance']['current_inventory_context']['note']
    assert 'fixed pseudo-CVSS' in detail['provenance']['factors'][0]['source']
    assert round(sum(f['contribution'] for f in detail['provenance']['factors']), 1) == detail['total_risk_score']
    with sessions() as db:
        db.add(Finding(id='FND-ML-HISTORICAL', title='Legacy', description='Fixture', category='Anomaly',
                       severity='High', confidence='Low', detection_method='Legacy', source='Fixture',
                       risk_score=67.4, recommended_mitigation='Investigate', verification_method='Unsupported'))
        db.add(RiskAssessment(finding_id='FND-ML-HISTORICAL', impact_score=70.6605, exposure_score=50,
               exploitation_score=65, criticality_score=95, difficulty_score=65, total_risk_score=67.4,
               severity_label='High', rationale='Historical fixture'))
        db.commit()
    legacy = client.get('/api/risk/FND-ML-HISTORICAL', headers=headers).json()
    assert legacy['provenance']['historical_telemetry_attribution_unverified'] is True
    assert legacy['total_risk_score'] == 67.4


def test_electricity_unassigned_rows_are_not_retroactively_attributed(runtime):
    from test_release_workflows import ASSET
    client, headers, sessions = runtime
    asset = client.post('/api/assets', headers=headers, json={**ASSET, 'domain': 'Electricity'}).json()
    rows = client.get('/api/telemetry/electricity', headers=headers).json()
    assert rows and all(row['asset_id'] is None for row in rows)
    result = client.post('/api/assessments/run', headers=headers, json={'asset_id': asset['id']}).json()
    assert any(c['asset_id'] == asset['id'] and c['status'] == 'no_attributed_telemetry' for c in result['telemetry_checks'])
    assert not any(f['id'].startswith('FND-ML-') for f in client.get('/api/findings', headers=headers, params={'asset_id': asset['id']}).json())
    with sessions() as db:
        assert db.query(ElectricityTelemetry).filter(ElectricityTelemetry.asset_id.isnot(None)).count() == 0


def test_stored_data_and_configuration_do_not_claim_physical_connectivity(runtime):
    client, headers, sessions = runtime
    probe = client.post('/api/integrations/water_sensor/test', headers=headers)
    assert probe.status_code == 200
    assert 'No physical sensor handshake was performed' in probe.json()['message']
    dashboard = client.get('/api/dashboard/summary', headers=headers).json()
    assert dashboard['electricity_monitoring']['source_label'] == 'Unassigned dataset'
    assert dashboard['vulnerability_intelligence']['nvd_status'] == 'Not checked'
    with sessions() as db:
        assistant = TaraAIAssistant()
        context = assistant._gather_context(db, None, None, 'general')
        assert context['latest_electricity_telemetry']['asset_id'] is None
        answer = assistant._generate_deterministic_explanation('electricity status', context, None, None, 'general')
        assert 'Unassigned dataset row' in answer
        assert 'RECORDED METER FEED' not in answer
