import os, secrets, subprocess, sys

def test_production_cors_and_auth_boundary():
    env=dict(os.environ, ENVIRONMENT='production', DEBUG='false', SECRET_KEY=secrets.token_urlsafe(48), TELEMETRY_HMAC_SECRET=secrets.token_urlsafe(48), ADMIN_BOOTSTRAP_PASSWORD='', CORS_ORIGINS=' https://agent-tara.onrender.com , https://second.example ', DATABASE_URL='sqlite:///:memory:')
    code="""
from fastapi.testclient import TestClient
from app.main import app
from app.core.config import settings
from app.database.session import get_db
app.dependency_overrides[get_db]=lambda: None
c=TestClient(app)
o='https://agent-tara.onrender.com'
assert settings.CORS_ORIGINS==[o,'https://second.example']
for origin, expected in [(o,200),('https://second.example',200),('https://evil.example',400),('http://localhost:5173',400)]:
 for path,method in [('/api/auth/login','POST'),('/api/dashboard/summary','GET')]:
  r=c.options(path,headers={'Origin':origin,'Access-Control-Request-Method':method,'Access-Control-Request-Headers':'authorization,content-type'})
  assert r.status_code==expected,r.text
  assert r.headers.get('access-control-allow-origin')==(origin if expected==200 else None)
r=c.post('/api/auth/login',json={},headers={'Origin':o})
assert r.status_code==422 and r.headers['access-control-allow-origin']==o
r=c.get('/api/auth/me',headers={'Origin':o})
assert r.status_code==401 and r.headers['access-control-allow-origin']==o
"""
    r=subprocess.run([sys.executable,'-B','-c',code],env=env,capture_output=True,text=True,timeout=25)
    assert r.returncode==0,r.stderr
