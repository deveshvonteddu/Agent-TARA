"""Bounded read-only discovery of the optional local standalone demonstration."""
import json
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler

LAB_URL = "http://127.0.0.1:8050"

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def standalone_lab_status():
    available = False
    try:
        # No credentials, proxies, redirects, scenario selection, RNG or stepping.
        with build_opener(ProxyHandler({}), NoRedirect()).open(
            Request(LAB_URL + "/api/state"), timeout=0.35
        ) as response:
            data = json.loads(response.read(262144))
            available = (response.status == 200 and isinstance(data, dict)
                         and isinstance(data.get("scenarios"), list)
                         and "current_readings" in data and "step" in data)
    except (OSError, ValueError):
        pass
    return {"available": available, "url": LAB_URL,
            "message": "Optional local lab is reachable." if available else
            "Optional standalone lab is offline. Start simulation-lab separately on 127.0.0.1:8050; the main simulator remains available."}
