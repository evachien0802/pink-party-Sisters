import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
import requests
from bs4 import BeautifulSoup

# ==========================================
# 請在此填入你的 Telegram Bot Token 與 Chat ID
# （提醒：請務必將 GitHub 儲存庫設為 Private）
# ==========================================
TELEGRAM_BOT_TOKEN = "9087867931:AAHRjLcoADVA4MTSyRr9EadxWHRCccqMZc8"
TELEGRAM_CHAT_ID = "9047591407"

# 指定地點經緯度（範例：新北市板橋區）
LATITUDE = 25.0143
LONGITUDE = 121.4672
LOCATION_NAME = "新北市板橋區"

# 降雨機率門檻（%）
RAIN_THRESHOLD = 60

# 台灣時區（UTC+8）
TZ_TW = timezone(timedelta(hours=8))


def send_telegram_message(text: str) -> None:
    """透過 Telegram Bot API 傳送訊息"""
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    resp = requests.post(url, json=payload, timeout=15)
    resp.raise_for_status()


def check_rain_probability() -> str | None:
    """查詢 Open-Meteo 今日最高降雨機率，超過 60% 回傳帶傘通知"""
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": LATITUDE,
        "longitude": LONGITUDE,
        "daily": "precipitation_probability_max",
        "timezone": "Asia/Taipei",
        "forecast_days": 1,
    }
    resp = requests.get(url, params=params, timeout=15)
    resp.raise_for_status()
    data = resp.json()

    probs = data.get("daily", {}).get("precipitation_probability_max", [])
    if not probs or probs[0] is None:
        return None

    max_prob = int(probs[0])
    print(f"[{LOCATION_NAME}] 今日最高降雨機率：{max_prob}%")

    if max_prob > RAIN_THRESHOLD:
        return (
            f"☔ <b>帶傘通知</b>\n"
            f"地點：{LOCATION_NAME}\n"
            f"今日最高降雨機率：<b>{max_prob}%</b>（超過 {RAIN_THRESHOLD}%）\n"
            f"出門記得帶傘！"
        )
    return None


def fetch_dgpa_suspension() -> list[str]:
    """抓取行政院人事行政總處停班停課公告"""
    url = "https://www.dgpa.gov.tw/typh/daily/nds.html"
    headers = {"User-Agent": "Mozilla/5.0"}
    resp = requests.get(url, headers=headers, timeout=15)
    resp.raise_for_status()
    resp.encoding = resp.apparent_encoding or "utf-8"

    soup = BeautifulSoup(resp.text, "html.parser")
    results: list[str] = []

    for row in soup.select("table tr"):
        cols = [
            re.sub(r"\s+", " ", td.get_text(" ", strip=True))
            for td in row.select("th, td")
        ]
        cols = [c for c in cols if c]
        if len(cols) >= 2:
            line = "｜".join(cols)
            if "無停班停課" not in line and line not in results:
                results.append(line)

    plain_text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))
    if not results and "無停班停課" in plain_text:
        return ["目前無停班停課訊息（來源：人事行政總處）"]

    return results


def fetch_ncdr_suspension() -> list[str]:
    """備援：抓取 NCDR 停班停課示警 Feed"""
    url = "https://alerts.ncdr.nat.gov.tw/RssAtomFeed.ashx?AlertType=33"
    resp = requests.get(url, timeout=15)
    resp.raise_for_status()

    root = ET.fromstring(resp.content)
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    entries = root.findall("atom:entry", ns)

    items: list[str] = []
    for entry in entries[:10]:
        title_el = entry.find("atom:title", ns)
        summary_el = entry.find("atom:summary", ns)
        title = title_el.text.strip() if title_el is not None and title_el.text else ""
        summary = (
            summary_el.text.strip() if summary_el is not None and summary_el.text else ""
        )
        clean_summary = re.sub(r"<[^>]+>", "", summary)
        clean_summary = re.sub(r"\s+", " ", clean_summary).strip()
        if title:
            items.append(f"• <b>{title}</b>：{clean_summary[:120]}")
    return items


def build_suspension_message() -> str:
    """組合台灣停班停課訊息"""
    now_str = datetime.now(TZ_TW).strftime("%Y-%m-%d %H:%M")
    try:
        dgpa_list = fetch_dgpa_suspension()
        if dgpa_list:
            body = "\n".join(dgpa_list[:20])
            return f"📢 <b>台灣停班停課資訊</b>（{now_str}）\n{body}"
    except Exception as exc:
        print(f"DGPA 抓取失敗，改用 NCDR 備援：{exc}")

    try:
        ncdr_list = fetch_ncdr_suspension()
        if ncdr_list:
            body = "\n".join(ncdr_list)
            return f"📢 <b>台灣停班停課資訊（NCDR）</b>（{now_str}）\n{body}"
    except Exception as exc:
        print(f"NCDR 抓取失敗：{exc}")

    return f"📢 <b>台灣停班停課資訊</b>（{now_str}）\n目前無停班停課訊息或資料來源暫時無法取得。"


def main() -> None:
    rain_msg = check_rain_probability()
    if rain_msg:
        send_telegram_message(rain_msg)

    suspension_msg = build_suspension_message()
    send_telegram_message(suspension_msg)


if __name__ == "__main__":
    main()
