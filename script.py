#!/usr/bin/env python3

import os
from dotenv import load_dotenv
from datetime import datetime
import pytz
import requests
from google import genai
from google.genai.types import GenerateContentConfig
from APIMS import get_aqi

load_dotenv()

tz = pytz.timezone("Asia/Kuala_Lumpur")
now = datetime.now(tz)

WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GOOGLE_WEATHER_API_KEY = os.environ.get("GOOGLE_WEATHER_API_KEY", "")

# ---------- CONSTANTS & MAPPINGS ----------
LAT, LON = 3.0438, 101.5806  # Subang Jaya

WEATHER_TYPE_ICONS = {
    "CLEAR": "☀️",
    "MOSTLY_CLEAR": "☀️",
    "PARTLY_CLOUDY": "⛅",
    "MOSTLY_CLOUDY": "☁️",
    "CLOUDY": "☁️",
    "FOG": "🌫️",
    "LIGHT_DRIZZLE": "🌦️",
    "DRIZZLE": "🌦️",
    "HEAVY_DRIZZLE": "🌧️",
    "LIGHT_RAIN": "🌦️",
    "LIGHT_TO_MODERATE_RAIN": "🌧️",
    "RAIN": "🌧️",
    "MODERATE_TO_HEAVY_RAIN": "🌧️",
    "HEAVY_RAIN": "🌧️",
    "RAIN_PERIODICALLY_HEAVY": "🌧️",
    "SCATTERED_SHOWERS": "🌦️",
    "RAIN_SHOWERS": "🌧️",
    "HEAVY_RAIN_SHOWERS": "🌧️",
    "THUNDERSTORM": "⛈️",
    "THUNDERSHOWER": "⛈️",
    "LIGHT_THUNDERSTORM_RAIN": "⛈️",
    "SCATTERED_THUNDERSTORMS": "⛈️",
    "HEAVY_THUNDERSTORM": "⛈️",
}


def get_aqi_label(v):
    if v <= 50:
        return "🟢 Good"
    if v <= 100:
        return "🟡 Moderate"
    if v <= 150:
        return "🟠 Unhealthy for sensitive groups"
    if v <= 200:
        return "🔴 Unhealthy"
    if v <= 300:
        return "🟣 Very unhealthy"
    return "⚫ Hazardous"


def get_weather_icon(wx_type: str) -> str:
    return WEATHER_TYPE_ICONS.get(wx_type, "🌡️")


def get_time_period(hour):
    if hour < 12:
        return "🌅 Morning", "morning"
    return "🌤️ Noon", "noon"


# ---------- 1. CHECK IF ALREADY SENT TODAY ----------
today = now.strftime("%Y-%m-%d")
state_file = "last_sent.txt"

if os.path.exists(state_file):
    with open(state_file) as f:
        if f.read().strip() == today:
            print(f"Message already sent today ({today}). Exiting.")
            exit()

period_label, tag = get_time_period(now.hour)

# ---------- 2. FETCH WEATHER & AQI ----------
hourly_weather = []
current_icon_url = None
try:
    params = {
        "key": GOOGLE_WEATHER_API_KEY,
        "location.latitude": LAT,
        "location.longitude": LON,
        "unitsSystem": "METRIC",
        "languageCode": "en",
    }

    cur_w = requests.get(
        "https://weather.googleapis.com/v1/currentConditions:lookup",
        params=params,
        timeout=15,
    ).json()

    temp = round(cur_w.get("temperature", {}).get("degrees", 0))
    cur_cond = cur_w.get("weatherCondition", {})
    wx_type = cur_cond.get("type", "")
    wx_text = cur_cond.get("description", {}).get("text") or wx_type or "Unknown"

    icon_base = cur_cond.get("iconBaseUri", "")
    if icon_base:
        current_icon_url = f"{icon_base}_dark.png"

    h_res = requests.get(
        "https://weather.googleapis.com/v1/forecast/hours:lookup",
        params={**params, "hours": 24, "pageSize": 24},
        timeout=15,
    ).json()

    for item in h_res.get("forecastHours", []):
        dt_info = item.get("displayDateTime", {})
        if (
            dt_info.get("year") != now.year
            or dt_info.get("month") != now.month
            or dt_info.get("day") != now.day
        ):
            continue

        hour_val = dt_info.get("hours", 0)
        hour_label = f"{hour_val:02d}:00"

        h_temp = round(item.get("temperature", {}).get("degrees", 0))
        h_cond = item.get("weatherCondition", {})
        h_type = h_cond.get("type", "")
        desc = h_cond.get("description", {}).get("text") or h_type or "Unknown"
        icon = get_weather_icon(h_type)

        hourly_weather.append(
            {
                "time": hour_label,
                "temp": h_temp,
                "type": h_type,
                "weather": desc,
                "icon": icon,
            }
        )

    aqi_val = get_aqi()
    aqi_label = get_aqi_label(aqi_val) if aqi_val is not None else "Unknown"
except Exception as e:
    print(f"Error fetching data: {e}")
    temp, wx_type, wx_text, aqi_val, aqi_label = 0, "", "Error", 0, "Unknown"

hourly_summary = ", ".join(
    f"{item['time']} {item['temp']}°C ({item['weather']})"
    for item in hourly_weather
)
hourly_lines = "\n".join(
    f"`{item['time']}` {item['icon']} **{item['temp']}°C** — {item['weather']}"
    for item in hourly_weather
)

# ---------- 3. GET GEMINI ADVICE ----------
advice = ""
if GEMINI_API_KEY:
    try:
        client = genai.Client(api_key=GEMINI_API_KEY)
        prompt = (
            "You are MAKAN, a friendly, street-smart Discord bot for a community in Subang Jaya, Malaysia. "
            f"Context tag: {tag} | Local time: {now.strftime('%H:%M')}. "
            f"Current conditions: {temp}°C, {wx_text}. "
            f"Upcoming/hourly forecast: {hourly_summary}. "
            "Give 1-2 short, punchy sentences of practical, friendly advice tailored to these conditions and time of day "
            "(e.g., commuting, rain/flooding, heat/hydration, or food/hangout timing in Subang Jaya). "
            "Do not use greetings (no 'Good morning/afternoon/evening'), do not just restate the raw numbers, "
            "and avoid generic advice like 'stay safe' or 'dress appropriately'. "
            "Output plain text only with at most one fitting emoji."
        )
        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt,
            config=GenerateContentConfig(temperature=0.0),
        )
        advice = f"\n💡 **Maka.vis Advice:** {response.text.strip()}\n"
    except Exception as e:
        print(f"Error fetching advice: {e}")

# ---------- 4. BUILD & SEND MESSAGE ----------
day = now.strftime("%A")
date = now.strftime("%d %B %Y")
icon = get_weather_icon(wx_type)

message = f"""{period_label}
📅 {day}, {date}

**Subang Jaya Weather**
{icon} **Now:** {temp}°C — {wx_text}

📋 **Hourly Forecast**
{hourly_lines or 'No remaining hourly data for today.'}

-# *Weather info is for reference only and may vary locally.*
{advice}

✨ **Check out my weather app:** [AI Weather Forecast](<https://ai-weather-forecast.pages.dev/>)

Have a great day everyone 🚀
"""

print(message)

if WEBHOOK_URL:
    response = requests.post(
        WEBHOOK_URL, json={"username": "MAKAN", "content": message}
    )

    if response.status_code in (200, 204):
        print("Webhook sent successfully.")
        with open(state_file, "w") as f:
            f.write(today)
    else:
        print(
            f"❌ Failed to send webhook. Discord returned Status Code: {response.status_code}"
        )
        print(f"Discord Error Message: {response.text}")
else:
    print("DISCORD_WEBHOOK environment variable not set. Message not sent.")
