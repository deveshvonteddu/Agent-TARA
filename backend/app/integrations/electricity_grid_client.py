import datetime
import httpx
from typing import Dict, Any, Optional
from app.core.config import settings

class ElectricityGridClient:
    """
    Live Power Grid Generation & Intelligence Integration Client.
    Fetches genuine real-time electrical grid generation mix and metrics from official public energy APIs:
    - National Grid ESO (Zero API key required; live generation mix)
    - U.S. Energy Information Administration (EIA) v2 (When EIA_API_KEY is configured)
    Caches responses to respect rate limits and handles upstream downtime gracefully.
    Never invents or fabricates live API responses.
    """

    def __init__(self):
        self._cached_data: Optional[Dict[str, Any]] = None
        self._cache_timestamp: Optional[datetime.datetime] = None
        self._cache_ttl_seconds = 300 # 5-minute cache

    async def get_live_grid_data(self) -> Dict[str, Any]:
        """Fetch live power grid generation data with caching and graceful error fallback."""
        now = datetime.datetime.now(datetime.timezone.utc)

        # Check in-memory cache
        if self._cached_data and self._cache_timestamp:
            age = (now - self._cache_timestamp).total_seconds()
            if age < self._cache_ttl_seconds:
                return {
                    **self._cached_data,
                    "is_cached": True,
                    "cache_age_seconds": round(age, 1)
                }

        # 1. Try U.S. EIA API v2 if EIA_API_KEY is configured
        if settings.EIA_API_KEY and len(settings.EIA_API_KEY.strip()) > 5:
            try:
                eia_result = await self._fetch_eia_api()
                if eia_result.get("success"):
                    self._cached_data = eia_result
                    self._cache_timestamp = now
                    return {**eia_result, "is_cached": False}
            except Exception as e:
                # Log and fall through to public National Grid feed
                pass

        # 2. Use Official National Grid ESO Public API (No API key required; verified live telemetry)
        try:
            ng_result = await self._fetch_national_grid_api()
            self._cached_data = ng_result
            self._cache_timestamp = now
            return {**ng_result, "is_cached": False}
        except Exception as e:
            # If network request fails, return clean connection status without inventing numbers
            if self._cached_data:
                return {
                    **self._cached_data,
                    "is_cached": True,
                    "connection_status": f"Stale / Upstream Error: {str(e)[:60]}",
                    "note": "Serving cached grid data due to upstream connection error."
                }
            return {
                "success": False,
                "connection_status": f"Unavailable: {str(e)[:80]}",
                "source": "Live Electricity Grid Feed",
                "timestamp": now.isoformat(),
                "error": str(e),
                "generation_mix": []
            }

    async def _fetch_national_grid_api(self) -> Dict[str, Any]:
        url = "https://api.carbonintensity.org.uk/generation"
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url)
            if resp.status_code != 200:
                raise Exception(f"National Grid API returned HTTP {resp.status_code}")
            
            payload = resp.json()
            data = payload.get("data", {})
            generation_mix = data.get("generationmix", [])
            from_time = data.get("from")
            to_time = data.get("to")

            # Format generation mix cleanly
            mix_list = [
                {
                    "fuel": item.get("fuel", "Unknown").capitalize(),
                    "percentage": float(item.get("perc", 0.0))
                }
                for item in generation_mix
            ]

            # Sort by percentage descending
            mix_list.sort(key=lambda x: x["percentage"], reverse=True)

            return {
                "success": True,
                "connection_status": "Connected (Live Feed)",
                "source": "National Grid ESO Public Generation Mix API",
                "documentation_url": "https://carbon-intensity.github.io/api-definitions/#generation",
                "units": "Percent of total regional grid generation (%)",
                "timestamp": to_time or datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "period_start": from_time,
                "period_end": to_time,
                "generation_mix": mix_list,
                "clean_energy_percentage": round(
                    sum(m["percentage"] for m in mix_list if m["fuel"] in ("Solar", "Wind", "Nuclear", "Hydro", "Biomass")),
                    1
                )
            }

    async def _fetch_eia_api(self) -> Dict[str, Any]:
        # EIA v2 electricity hourly endpoint
        url = f"https://api.eia.gov/v2/electricity/rto/daily-region-sub-ba-data/data/?api_key={settings.EIA_API_KEY}&frequency=daily&data[0]=value&facets[respondent][]=US48&sort[0][column]=period&sort[0][direction]=desc&length=10"
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url)
            if resp.status_code != 200:
                raise Exception(f"U.S. EIA API returned HTTP {resp.status_code}")
            data = resp.json()
            rows = data.get("response", {}).get("data", [])
            return {
                "success": True,
                "connection_status": "Connected (Live EIA Feed)",
                "source": "U.S. Energy Information Administration (EIA) v2 API",
                "documentation_url": "https://www.eia.gov/opendata/browser/electricity",
                "units": "Megawatthours (MWh)",
                "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "records": rows[:5]
            }

electricity_grid_client = ElectricityGridClient()
