import requests
import time

# Simple cache (avoid calling API too frequently)
WEATHER_CACHE = {}
CACHE_EXPIRY = 600  # 10 minutes


def get_weather(lat, lon):
    """
    Fetch current weather + daily forecast from Open-Meteo API
    """

    cache_key = f"{lat}-{lon}"

    # Return cached data if valid
    if cache_key in WEATHER_CACHE:
        cached_data, timestamp = WEATHER_CACHE[cache_key]
        if time.time() - timestamp < CACHE_EXPIRY:
            return cached_data

    try:
        url = (
            "https://api.open-meteo.com/v1/forecast"
            f"?latitude={lat}"
            f"&longitude={lon}"
            "&current_weather=true"
            "&daily=temperature_2m_max,temperature_2m_min,precipitation_sum"
            "&timezone=auto"
        )

        response = requests.get(url, timeout=10)
        data = response.json()

        current = data.get("current_weather", {})
        daily = data.get("daily", {})

        result = {
            "current": {
                "temperature": current.get("temperature"),
                "windspeed": current.get("windspeed"),
                "winddirection": current.get("winddirection"),
                "weathercode": current.get("weathercode"),
                "time": current.get("time"),
            },
            "daily": {
                "dates": daily.get("time", []),
                "max_temp": daily.get("temperature_2m_max", []),
                "min_temp": daily.get("temperature_2m_min", []),
                "precipitation": daily.get("precipitation_sum", [])
            }
        }

        # Save to cache
        WEATHER_CACHE[cache_key] = (result, time.time())

        return result

    except Exception as e:
        return {"error": str(e)}