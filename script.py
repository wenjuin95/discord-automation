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

# ---------- CONSTANTS & MAPPINGS ----------
LAT, LON = 3.0438, 101.5806  # Subang Jaya

WX = {
    0: "Clear",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Fog",
    51: "Light drizzle",
    53: "Drizzle",
    55: "Heavy drizzle",
    61: "Light rain",
    63: "Rain",
    65: "Heavy rain",
    80: "Showers",
    81: "Showers",
    82: "Violent showers",
    95: "Thunderstorm",
    96: "Thunderstorm",
    99: "Thunderstorm",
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


def get_weather_icon(code):
    match code:
        case 0 | 1:
            return "☀️"
        case 2 | 3:
            return "☁️"
        case 45 | 48:
            return "🌫️"
        case 51 | 53 | 55 | 61 | 63 | 65 | 80 | 81 | 82:
            return "🌧️"
        case 95 | 96 | 99:
            return "⛈️"
        case _:
            return "🌡️"


def get_time_period(hour):
    if hour < 12:
        return "🌅 **Morning**", "morning"
    return "🌤️ **Noon**", "noon"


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
try:
    w_res = requests.get(
        f"https://api.open-meteo.com/v1/forecast"
        f"?latitude={LAT}&longitude={LON}"
        f"&current=temperature_2m,relative_humidity_2m,weather_code"
        f"&hourly=temperature_2m,weather_code"
        f"&forecast_days=1"
        f"&timezone=Asia%2FKuala_Lumpur",
        timeout=15,
    ).json()

    cur_w = w_res.get("current", {})
    temp = round(cur_w.get("temperature_2m", 0))
    wx_code = cur_w.get("weather_code", -1)
    wx_text = WX.get(wx_code, "Unknown")

    hourly_data = w_res.get("hourly", {})
    times = hourly_data.get("time", [])
    temps = hourly_data.get("temperature_2m", [])
    codes = hourly_data.get("weather_code", [])

    for t_str, h_temp, h_code in zip(times, temps, codes):
        hour_label = datetime.fromisoformat(t_str).strftime("%H:%M")
        rounded_temp = round(h_temp) if h_temp is not None else 0
        desc = WX.get(h_code, "Unknown")
        icon = get_weather_icon(h_code)
        hourly_weather.append(
            {
                "time": hour_label,
                "temp": rounded_temp,
                "code": h_code,
                "weather": desc,
                "icon": icon,
            }
        )

    aqi_val = get_aqi()
    aqi_label = get_aqi_label(aqi_val) if aqi_val is not None else "Unknown"
except Exception as e:
    print(f"Error fetching data: {e}")
    temp, wx_code, wx_text, aqi_val, aqi_label = 0, -1, "Error", 0, "Unknown"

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
time_str = now.strftime("%H:%M")
icon = get_weather_icon(wx_code)

message = f"""{period_label}
📅 {day}, {date}

**Subang Jaya Weather**

📋 **Hourly Forecast**
{hourly_lines}

-# *Weather info is for reference only and may vary locally.*
{advice}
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
