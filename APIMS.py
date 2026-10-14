import datetime
import requests

cookies = {
    '_ga': 'GA1.1.82351272.1790069520',
    '_ga_TZ2X3H0DQE': 'GS2.1.s1791440541$o5$g1$t1791440868$j50$l0$h1881250746',
}

headers = {
    'accept': 'application/json, text/plain, */*',
    'accept-language': 'en-US,en;q=0.9,zh-CN;q=0.8,zh;q=0.7',
    'priority': 'u=1, i',
    'referer': 'https://eqms.doe.gov.my/APIMS/main',
    'sec-ch-ua': '"Chromium";v="154", "Google Chrome";v="154", "Not A(Brand";v="99"',
    'sec-ch-ua-mobile': '?0',
    'sec-ch-ua-platform': '"Windows"',
    'sec-fetch-dest': 'empty',
    'sec-fetch-mode': 'cors',
    'sec-fetch-site': 'same-origin',
    'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/154.0.0.0 Safari/537.36',
}

today_date = datetime.datetime.now().strftime("%Y-%m-%d")

response = requests.get(
    f'https://eqms.doe.gov.my/api3/publicportalapims/apitablehourly?stateid=10&datetime={today_date}T14:00:00&',
    cookies=cookies,
    headers=headers,
)

def get_aqi():
    try:
        if response.status_code == 200:
            data = response.json()
            records = data.get("api_table_hourly", [])

            # Filter for Petaling Jaya (PJ) or Subang
            target_records = [
                r for r in records
                if any(place in str(r.get("STATION_LOCATION", "")).lower() for place in ["petaling jaya", "subang", "pj"])
            ]

            if target_records:
                latest = target_records[0]
                time = latest.get("DATETIME", "").replace("T", " ")
                # print(f"Latest: {latest.get('STATION_LOCATION')} at {time} | API: {latest.get('API')}")
                return latest.get("API")
            else:
                # print("No records found matching 'Petaling Jaya' or 'Subang'.")
                return None
    except Exception as e:
        # print(f"Error fetching data: {e}")
        return None

