import time
import requests
import threading
import os
import xml.etree.ElementTree as ET
from flask import Flask, render_template_string
import telebot
import google.generativeai as genai

app = Flask('')

# ======= [ CONFIGURATION - TOKENS & KEYS ] =======
TG_TOKEN = os.getenv("TG_TOKEN", "8646909789:AAEHviwhSkNKyMaw6jTIGz_02jxxE8SafvY")
GROUP_CHAT_ID = int(os.getenv("GROUP_CHAT_ID", "-1003940722388"))
CRYPTO_PRIVATE_CHAT_ID = int(os.getenv("CRYPTO_PRIVATE_CHAT_ID", "1553473784"))
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "AQ.Ab8RN6K9vAEQneK0aEiPfGXz90zd7_Zs42vM738t8vLVbA08Jw")

# ======= [ FACEBOOK PAGE AUTO POST CONFIG ] =======
FB_PAGE_ID = os.getenv("FB_PAGE_ID", "61596981080298")
FB_PAGE_ACCESS_TOKEN = os.getenv("FB_PAGE_ACCESS_TOKEN", "YOUR_PAGE_ACCESS_TOKEN_HERE")

genai.configure(api_key=GOOGLE_API_KEY)
GEMINI_MODEL = "gemini-2.5-flash"

# =========================================================
# ✍️ [ ADMIN INPUT ] - ဆီလုပ်ငန်းသတင်းများ ရေးထည့်ရန်နေရာ
# =========================================================
ADMIN_MESSAGE = """● QR စနစ်ဖြင့်တစ်နိုင်ငံလုံး ဆိုင်ပေါင်း ၁၉၂၇ ဆိုင်တပ်ဆင်ရောင်းချ ပေးနေပါသည်
● မန်ဘာများအားလုံး မိမိတို့ ပိုင်ဆိုင်မှုကို သေချာ စီမံခန့်ခွဲကြပါရန်။"""

# =========================================================
# 💵 [ MANUAL MOPS INPUT ] - MOPS MOGAS (RON 92) နှင့် MOPS 10PPM (DIESEL) ဈေးထည့်ရန်
# =========================================================
MOPS_N1B2_PRICE = 95.70
MOPS_SGB2_PRICE = 128.26
# =========================================================

current_market_cache = {
    "prices": {"WTI": 71.70, "BRENT": 76.00},
    "display_prices": {"WTI": "$71.70", "BRENT": "$76.00"},
    "trends": {"WTI": "up", "BRENT": "up"},
    "mops_prices": {"MOGAS": MOPS_N1B2_PRICE, "GASOLINE": MOPS_SGB2_PRICE},
    "mops_display": {"MOGAS": f"${MOPS_N1B2_PRICE:,.2f}", "GASOLINE": f"${MOPS_SGB2_PRICE:,.2f}"},
    "mops_signals": {"MOGAS": "BUY ▲", "GASOLINE": "BUY ▲"},
    "last_update": "N/A",
    "wti_gauge": 50,
    "brent_gauge": 55,
    "mogas_gauge": 60,
    "diesel_gauge": 65,
    "ai_news": "● ကမ္ဘာ့ရေနံဈေးကွက်သတင်းများကို AI ဖြင့် သေချာစွာ အနှစ်ချုပ် သုံးသပ်နေပါသည်...",
    "last_mops_text": "No custom MOPS news forwarded from group yet. Waiting for member updates...",
    "admin_intel": ADMIN_MESSAGE
}

DASHBOARD_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>⚡ Kyaw Gyi Energy Intelligence Hub</title>
    <script src="https://cdn.jsdelivr.net/npm/apexcharts"></script>
    <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@500;700;800&display=swap" rel="stylesheet">
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; font-family: 'Plus Jakarta Sans', sans-serif; }
        body { background-color: #0b0f19; color: #f1f5f9; padding: 15px; }
        .container { max-width: 1200px; margin: 0 auto; width: 100%; }
        header { text-align: center; margin-bottom: 20px; border-bottom: 1px solid #1e293b; padding-bottom: 15px; }
        h1 { font-size: 1.5rem; color: #38bdf8; font-weight: 800; }
        .greeting { color: #FFD700; font-size: 1rem; font-weight: bold; display: block; margin-top: 6px; }
        .sync-time { color: #64748b; font-size: 0.8rem; font-weight: bold; display: block; margin-top: 4px; }
        .section-title { font-size: 0.95rem; color: #38bdf8; font-weight: bold; text-align: center; margin-bottom: 15px; text-transform: uppercase; }
        .grid-2 { display: grid; grid-template-columns: repeat(2, 1fr); gap: 15px; margin-bottom: 15px; }
        .grid-3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 15px; margin-bottom: 15px; }
        .card { background: #111726; border-radius: 14px; border: 1px solid #1e293b; padding: 16px; text-align: center; }
        .card-title { font-size: 0.85rem; color: #94a3b8; font-weight: bold; text-transform: uppercase; margin-bottom: 8px; }
        .price-val { font-size: 1.4rem; font-weight: 800; color: #ffffff; margin-bottom: 10px; }
        .badge { display: inline-block; padding: 4px 12px; border-radius: 20px; font-size: 0.75rem; font-weight: 800; }
        .badge-buy { background-color: #10b981; color: #ffffff; }
        .badge-sell { background-color: #ef4444; color: #ffffff; }
        .gauge-card { background: #111726; border-radius: 14px; padding: 12px; border: 1px solid #1e293b; text-align: center; display: flex; flex-direction: column; align-items: center; }
        .gauge-header { font-size: 0.75rem; color: #94a3b8; font-weight: bold; margin-bottom: 8px; }
        .chart-container { width: 100%; height: 110px; display: flex; justify-content: center; align-items: center; }
        .ta-box { background: #111726; border: 1px solid #1e293b; border-radius: 14px; padding: 16px; margin-bottom: 15px; text-align: center; }
        .news-card-title { font-size: 0.85rem; color: #94a3b8; font-weight: bold; margin-bottom: 12px; border-bottom: 1px solid #1e293b; padding-bottom: 6px; text-align: left; }
        .news-box { line-height: 1.7; font-size: 0.9rem; color: #e2e8f0; white-space: pre-line; text-align: left; }
        footer { text-align: center; color: #ef4444; font-size: 0.8rem; font-weight: bold; padding: 12px; background: #070a12; border-radius: 12px; border: 1px solid rgba(239, 68, 68, 0.2); margin-top: 10px; }
        @media (max-width: 768px) {
            .grid-2, .grid-3 { grid-template-columns: 1fr; gap: 12px; }
        }
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>Oil Energy Intelligence Hub Dashboard</h1>
            <span class="greeting">(မင်္ဂလာရှိသောနေ့လေးဖြစ်ပါစေ)</span>
            <span class="sync-time">Last Sync: {{ data.last_update }}</span>
        </header>

        <div class="section-title">📊 Live Market Prices & MOPS Update</div>
        <div class="grid-2">
            <div class="card">
                <div class="card-title">WTI Crude</div>
                <div class="price-val">{{ data.display_prices.WTI }}</div>
                <div><span class="badge {{ 'badge-buy' if data.trends.WTI == 'up' else 'badge-sell' }}">{{ 'BUY ▲' if data.trends.WTI == 'up' else 'SELL ▼' }}</span></div>
            </div>
            <div class="card">
                <div class="card-title">Brent Oil</div>
                <div class="price-val">{{ data.display_prices.BRENT }}</div>
                <div><span class="badge {{ 'badge-buy' if data.trends.BRENT == 'up' else 'badge-sell' }}">{{ 'BUY ▲' if data.trends.BRENT == 'up' else 'SELL ▼' }}</span></div>
            </div>
        </div>

        <div class="grid-2">
            <div class="card">
                <div class="card-title">MOPS MOGAS</div>
                <div class="price-val" style="color: #38bdf8;">{{ data.mops_display.MOGAS }}</div>
                <div><span class="badge {{ 'badge-buy' if 'BUY' in data.mops_signals.MOGAS else 'badge-sell' }}">{{ data.mops_signals.MOGAS }}</span></div>
            </div>
            <div class="card">
                <div class="card-title">MOPS DIESEL 10PPM</div>
                <div class="price-val" style="color: #38bdf8;">{{ data.mops_display.GASOLINE }}</div>
                <div><span class="badge {{ 'badge-buy' if 'BUY' in data.mops_signals.GASOLINE else 'badge-sell' }}">{{ data.mops_signals.GASOLINE }}</span></div>
            </div>
        </div>

        <div class="section-title" style="margin-top: 20px;">📈 Market Sentiment Gauges</div>
        <div class="grid-2">
            <div class="gauge-card"><div class="gauge-header">🛢 WTI Crude</div><div class="chart-container"><div id="wtiGauge"></div></div></div>
            <div class="gauge-card"><div class="gauge-header">🔥 Brent Oil</div><div class="chart-container"><div id="brentGauge"></div></div></div>
        </div>
        <div class="grid-2">
            <div class="gauge-card"><div class="gauge-header">⛽ MOPS MOGAS</div><div class="chart-container"><div id="mogasGauge"></div></div></div>
            <div class="gauge-card"><div class="gauge-header">🚛 MOPS DIESEL</div><div class="chart-container"><div id="dieselGauge"></div></div></div>
        </div>

        <div class="ta-box">
            <div class="news-card-title" style="color: #fbbf24; text-align: center; border-bottom: none; margin-bottom: 8px;">📐 TECHNICAL ANALYSIS & INDICATORS SUMMARY</div>
            <div style="display: flex; justify-content: space-around; flex-wrap: wrap; gap: 10px; margin-top: 10px;">
                <div><strong>MOGAS Signal:</strong> <span style="color: #38bdf8;">{{ data.mops_signals.MOGAS }}</span></div>
                <div><strong>DIESEL Signal:</strong> <span style="color: #38bdf8;">{{ data.mops_signals.GASOLINE }}</span></div>
                <div><strong>Summary Trend:</strong> <span style="color: #10b981;">Active Market Tracking</span></div>
            </div>
        </div>

        <div class="grid-3" style="margin-top: 15px;">
            <div class="card" style="border: 1px solid rgba(255, 215, 0, 0.4); text-align: left;">
                <div class="news-card-title" style="color: #FFD700; border-bottom-color: rgba(255, 215, 0, 0.2);">✍️ ADMIN INTEL & OUTLOOK</div>
                <div class="news-box" style="color: #ffeaa7;">{{ data.admin_intel }}</div>
            </div>
            <div class="card" style="text-align: left;">
                <div class="news-card-title" style="color: #60a5fa; border-bottom-color: #2e3d56;">🤖 OIL MARKET AI ANALYSIS</div>
                <div class="news-box">{{ data.ai_news }}</div>
            </div>
            <div class="card" style="text-align: left;">
                <div class="news-card-title" style="color: #34d399; border-bottom-color: #2e3d56;">📢 MEMBER DAILY MOPS TRACKER</div>
                <div class="news-box" style="background: #090f1d; padding: 12px; border-radius: 10px; font-size: 0.85rem;">{{ data.last_mops_text }}</div>
            </div>
        </div>

        <footer>⚠️ အရောင်းအဝယ်မပြုလုပ်ပါ သတင်းအချက်အလက်တင်ပြခြင်းပါ</footer>
    </div>

    <script>
        function getGaugeColor(value) { return value >= 50 ? '#10b981' : '#ef4444'; }
        function createGaugeOptions(value, labelText) {
            return {
                series: [value],
                chart: { type: 'radialBar', height: 130, sparkline: { enabled: true } },
                plotOptions: {
                    radialBar: {
                        startAngle: -90, endAngle: 90,
                        track: { background: '#1e293b', strokeWidth: '75%' },
                        dataLabels: {
                            name: { show: false },
                            value: { offsetY: -2, fontSize: '12px', fontWeight: 700, color: '#ffffff',
                                formatter: function(val) { return val >= 50 ? 'Bullish' : 'Bearish'; }
                            }
                        }
                    }
                },
                fill: { colors: [getGaugeColor(value)] },
                labels: [labelText],
                theme: { mode: 'dark' }
            };
        }
        new ApexCharts(document.querySelector("#wtiGauge"), createGaugeOptions({{ data.wti_gauge }}, 'WTI')).render();
        new ApexCharts(document.querySelector("#brentGauge"), createGaugeOptions({{ data.brent_gauge }}, 'BRENT')).render();
        new ApexCharts(document.querySelector("#mogasGauge"), createGaugeOptions({{ data.mogas_gauge }}, 'MOGAS')).render();
        new ApexCharts(document.querySelector("#dieselGauge"), createGaugeOptions({{ data.diesel_gauge }}, 'DIESEL')).render();
    </script>
</body>
</html>
"""

@app.route('/')
def home():
    return render_template_string(DASHBOARD_HTML, data=current_market_cache)

bot = telebot.TeleBot(TG_TOKEN)

def ask_gemini(prompt: str) -> str:
    if not GOOGLE_API_KEY:
        return ""
    try:
        model = genai.GenerativeModel(GEMINI_MODEL)
        response = model.generate_content(prompt)
        return response.text.strip() if (response and response.text) else ""
    except Exception as e:
        print(f"Gemini generate error: {e}", flush=True)
        return ""

def post_to_facebook_page(message: str):
    if not FB_PAGE_ACCESS_TOKEN or FB_PAGE_ACCESS_TOKEN == "YOUR_PAGE_ACCESS_TOKEN_HERE":
        return
    try:
        url = f"https://graph.facebook.com/v19.0/{FB_PAGE_ID}/feed"
        payload = {
            "message": message.replace("**", ""),
            "access_token": FB_PAGE_ACCESS_TOKEN
        }
        res = requests.post(url, data=payload, timeout=15)
        print("FB Page Post Response:", res.status_code, res.text, flush=True)
    except Exception as e:
        print(f"FB Page Post Error: {e}", flush=True)

def update_ai_analysis(prices):
    try:
        headlines = []
        rss_url = "https://www.cnbc.com/id/19832390/device/rss/rss.html"
        res = requests.get(rss_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=6)
        root = ET.fromstring(res.content)
        for item in root.findall('.//item')[:4]:
            title_el = item.find('title')
            if title_el is not None and title_el.text:
                headlines.append(title_el.text.strip())

        raw_news = " | ".join(headlines) if headlines else "Oil market metrics are shifting."
        prompt = (
            "Analyze the following oil prices and energy market news to provide a brief 3-bullet-point summary in Burmese. "
            "Keep it short, clear, and highly focused on petroleum/crude oil trends.\n\n"
            f"Prices: WTI={prices['WTI']}, Brent={prices['BRENT']}\n"
            f"News: {raw_news}\n\n"
            "Requirements:\n"
            "1. Output exactly 3 bullet points starting with '●'.\n"
            "2. Write completely in clean Burmese language.\n"
            "3. Do NOT mention gold, cryptocurrency, bitcoin, or currency indexes."
        )
        text = ask_gemini(prompt)
        if text and len(text) > 10:
            return text
    except Exception as e:
        print(f"Gemini oil error: {e}", flush=True)
    return "● ကမ္ဘာ့ရေနံဈေးကွက်သည် လက်ရှိအခြေအနေတွင် ပုံမှန်အတိုင်း ဆက်လက်ရွေ့လျားနေပါသည်။\n● နိုင်ငံတကာစွမ်းအင်လိုအပ်ချက်နှင့် ထုတ်လုပ်မှုအခြေအနေများကို စောင့်ကြည့်ရပါမည်။"

def fetch_binance_symbol_intel(symbol: str) -> dict:
    base_url = "https://data-api.binance.vision/api/v3"
    t_res = requests.get(f"{base_url}/ticker/24hr", params={"symbol": symbol}, timeout=8).json()
    k_res = requests.get(f"{base_url}/klines", params={"symbol": symbol, "interval": "4h", "limit": 14}, timeout=8).json()

    closes = [float(c[4]) for c in k_res]
    latest = k_res[-1]
    total_vol = float(latest[5])
    taker_buy_vol = float(latest[9])
    buy_ratio = round((taker_buy_vol / total_vol * 100), 1) if total_vol > 0 else 50.0
    sell_ratio = round(100.0 - buy_ratio, 1)

    sma_7 = round(sum(closes[-7:]) / 7, 2)
    sma_14 = round(sum(closes) / len(closes), 2)

    return {
        "symbol": symbol,
        "price": round(float(t_res["lastPrice"]), 2),
        "change_24h": round(float(t_res["priceChangePercent"]), 2),
        "high_24h": round(float(t_res["highPrice"]), 2),
        "low_24h": round(float(t_res["lowPrice"]), 2),
        "volume_24h_usdt": round(float(t_res["quoteVolume"]) / 1_000_000, 2),
        "buy_pressure_pct": buy_ratio,
        "sell_pressure_pct": sell_ratio,
        "sma_7_4h": sma_7,
        "sma_14_4h": sma_14,
    }

def fetch_binance_crypto_headlines() -> str:
    headlines = []
    feeds = [
        "https://cointelegraph.com/rss/tag/bitcoin",
        "https://cointelegraph.com/rss/tag/ethereum"
    ]
    for feed_url in feeds:
        try:
            res = requests.get(feed_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=6)
            root = ET.fromstring(res.content)
            for item in root.findall('.//item')[:3]:
                title_el = item.find('title')
                if title_el is not None and title_el.text:
                    headlines.append(title_el.text.strip())
        except Exception:
            continue
    return " | ".join(headlines[:6]) if headlines else "No major breaking headlines in the last few hours."

def generate_btc_eth_ai_report() -> str:
    btc = fetch_binance_symbol_intel("BTCUSDT")
    eth = fetch_binance_symbol_intel("ETHUSDT")
    news = fetch_binance_crypto_headlines()

    prompt = f"""
    You are a Binance-style Spot & Futures Market Intelligence Analyst focusing ONLY on BTC and ETH.
    Based on the live trading metrics and latest news below, write a clean, structured Burmese report.
    Do NOT use markdown symbols like ** or __ or * in your output. Use plain text and emojis only.

    BTC Data: {btc}
    ETH Data: {eth}
    Latest Headlines: {news}

    Format your response strictly with these sections in Burmese:
    1. 📰 သတင်းနှင့် ဈေးကွက်အနှစ်ချုပ် (Market Drivers): (2 concise bullet points on what is moving BTC & ETH)
    2. ⚖️ အရောင်း/အဝယ် အခြေအနေ (Buy/Sell Flow): (Analyze the buy vs sell pressure % and 4H SMA trend for BTC & ETH)
    3. 🔮 ဈေးအတက်/အကျ ခန့်မှန်းသုံးသပ်ချက် (Outlook & Levels):
       - BTC: Support, Resistance, and short-term bias (Bullish / Bearish / Neutral)
       - ETH: Support, Resistance, and short-term bias (Bullish / Bearish / Neutral)
    Keep it sharp, objective, and easy to read on Telegram. Do not give financial advice.
    """

    ai_summary = ask_gemini(prompt)
    if not ai_summary:
        ai_summary = (
            "1. 📰 သတင်းနှင့် ဈေးကွက်အနှစ်ချုပ်:\n"
            f"● BTC နှင့် ETH ဈေးကွက်များသည် 24H ပြောင်းလဲမှု ({btc['change_24h']:+}% / {eth['change_24h']:+}%) ဖြင့် လှုပ်ရှားနေပါသည်။\n"
            "● လတ်တလော ခရစ်တိုသတင်းများနှင့် ငွေကြေးစီးဆင်းမှုအပေါ် ဈေးကွက်က စောင့်ကြည့်နေပါသည်။\n\n"
            "2. ⚖️ အရောင်း/အဝယ် အခြေအနေ:\n"
            f"● BTC 4H Buy/Sell: {btc['buy_pressure_pct']}% / {btc['sell_pressure_pct']}% (SMA7: ${btc['sma_7_4h']:,.2f} vs SMA14: ${btc['sma_14_4h']:,.2f})\n"
            f"● ETH 4H Buy/Sell: {eth['buy_pressure_pct']}% / {eth['sell_pressure_pct']}% (SMA7: ${eth['sma_7_4h']:,.2f} vs SMA14: ${eth['sma_14_4h']:,.2f})\n\n"
            "3. 🔮 ဈေးအတက်/အကျ ခန့်မှန်းသုံးသပ်ချက်:\n"
            f"● BTC: Low ${btc['low_24h']:,.2f} ~ High ${btc['high_24h']:,.2f}\n"
            f"● ETH: Low ${eth['low_24h']:,.2f} ~ High ${eth['high_24h']:,.2f}"
        )
    ai_summary = ai_summary.replace("**", "").replace("__", "")

    btc_arrow = "▲" if btc["change_24h"] >= 0 else "▼"
    eth_arrow = "▲" if eth["change_24h"] >= 0 else "▼"

    return (
        "💎 BINANCE AI INTEL: BTC & ETH UPDATE 💎\n\n"
        "💰 Live Update ဈေးနှုန်းများ (24H):\n"
        f"• BTC/USDT: ${btc['price']:,.2f} ({btc['change_24h']:+}% {btc_arrow})\n"
        f"  └ High: ${btc['high_24h']:,.2f} | Low: ${btc['low_24h']:,.2f} | Vol: ${btc['volume_24h_usdt']}M\n"
        f"  └ ဝယ်အား/ရောင်းအား: 🟢 Buy {btc['buy_pressure_pct']}% vs 🔴 Sell {btc['sell_pressure_pct']}%\n\n"
        f"• ETH/USDT: ${eth['price']:,.2f} ({eth['change_24h']:+}% {eth_arrow})\n"
        f"  └ High: ${eth['high_24h']:,.2f} | Low: ${eth['low_24h']:,.2f} | Vol: ${eth['volume_24h_usdt']}M\n"
        f"  └ ဝယ်အား/ရောင်းအား: 🟢 Buy {eth['buy_pressure_pct']}% vs 🔴 Sell {eth['sell_pressure_pct']}%\n\n"
        f"{ai_summary}\n\n"
        f"🕒 Sync: {time.strftime('%I:%M %p')}\n"
        "⚠️ သတင်းအချက်အလက်နှင့် နည်းပညာပိုင်း သုံးသပ်ချက်သာ ဖြစ်ပါသည်။"
    )

def fetch_yahoo_oil_price(symbol):
    try:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=1m&range=1d"
        headers = {'User-Agent': 'Mozilla/5.0'}
        response = requests.get(url, headers=headers, timeout=6).json()
        meta = response['chart']['result'][0]['meta']
        price = meta['regularMarketPrice']
        prev_close = meta['previousClose']
        trend = "up" if price >= prev_close else "down"
        return round(float(price), 2), trend
    except Exception as e:
        print(f"Yahoo Finance error for {symbol}: {e}", flush=True)
        return None, None

def update_dashboard_data():
    prices = current_market_cache["prices"].copy()
    disp = current_market_cache["display_prices"].copy()
    trends = current_market_cache["trends"].copy()

    wti_p, wti_t = fetch_yahoo_oil_price("CL=F")
    if wti_p:
        prices["WTI"] = wti_p
        trends["WTI"] = wti_t

    brent_p, brent_t = fetch_yahoo_oil_price("BZ=F")
    if brent_p:
        prices["BRENT"] = brent_p
        trends["BRENT"] = brent_t
    else:
        prices["BRENT"] = round(prices["WTI"] + 4.10, 2)
        trends["BRENT"] = trends["WTI"]

    for key in ["WTI", "BRENT"]:
        disp[key] = f"${prices[key]:,.2f}"

    mops_prices = {"MOGAS": MOPS_N1B2_PRICE, "GASOLINE": MOPS_SGB2_PRICE}
    mops_display = {"MOGAS": f"${MOPS_N1B2_PRICE:,.2f}", "GASOLINE": f"${MOPS_SGB2_PRICE:,.2f}"}

    current_market_cache["prices"] = prices
    current_market_cache["display_prices"] = disp
    current_market_cache["trends"] = trends
    current_market_cache["mops_prices"] = mops_prices
    current_market_cache["mops_display"] = mops_display
    current_market_cache["last_update"] = time.strftime("%I:%M %p")
    current_market_cache["wti_gauge"] = 65 if trends["WTI"] == "up" else 45
    current_market_cache["brent_gauge"] = 68 if trends["BRENT"] == "up" else 48
    current_market_cache["mogas_gauge"] = 60
    current_market_cache["diesel_gauge"] = 65

def generate_telegram_msg():
    d = current_market_cache["display_prices"]
    t = current_market_cache["trends"]
    mops_d = current_market_cache["mops_display"]
    mops_s = current_market_cache["mops_signals"]

    return (
        "✨ 🛢 **(မင်္ဂလာရှိသောနေ့လေးဖြစ်ပါစေ)** 🛢 ✨\n\n"
        "📊 **Energy Market Intelligence Update**\n\n"
        "🌍 **Live Market Prices:**\n"
        f"• **WTI Crude:** {d['WTI']} ({'BUY' if t['WTI']=='up' else 'SELL'})\n"
        f"• **Brent Oil:** {d['BRENT']} ({'BUY' if t['BRENT']=='up' else 'SELL'})\n"
        f"• **MOPS MOGAS:** {mops_d['MOGAS']} ({mops_s['MOGAS']})\n"
        f"• **MOPS DIESEL 10PPM:** {mops_d['GASOLINE']} ({mops_s['GASOLINE']})\n\n"
        f"✍️ **Admin Intel & Outlook:**\n{current_market_cache['admin_intel']}\n\n"
        f"🤖 **AI Analysis:**\n{current_market_cache['ai_news']}\n\n"
        f"🕒 Sync: {current_market_cache['last_update']}\n\n"
        "⚠️ **အရောင်းအဝယ်မပြုလုပ်ပါ သတင်းအချက်အလက်တင်ပြခြင်းပါ**"
    )

@bot.message_handler(commands=['start', 'btc', 'eth', 'crypto', 'ping'])
def handle_commands(m):
    txt = (m.text or "").strip().lower()
    if txt.startswith("/ping"):
        bot.reply_to(m, f"✅ Bot Active! Chat ID: {m.chat.id}")
        return
    if txt.startswith("/start"):
        bot.reply_to(m, "✅ Crypto & Market Bot Active! /eth သို့မဟုတ် /btc ရိုက်ပို့ပြီး သုံးသပ်ချက် ကြည့်နိုင်ပါတယ်။")
        return
    if CRYPTO_PRIVATE_CHAT_ID != 0 and m.chat.id != CRYPTO_PRIVATE_CHAT_ID:
        bot.reply_to(m, "🔒 ဒီ Crypto Report က Private Chat သီးသန့် ဖြစ်ပါတယ်။")
        return
    try:
        bot.reply_to(m, "⏳ Binance မှ BTC & ETH ဒေတာနှင့် သတင်းများ စုဆောင်းသုံးသပ်နေပါသည်...")
        report = generate_btc_eth_ai_report()
        bot.send_message(m.chat.id, report)
    except Exception as e:
        bot.reply_to(m, f"⚠️ Error: {e}")

@bot.message_handler(func=lambda m: True)
def handle_msg(m):
    if not m.text:
        return
    txt = m.text.strip().lower()

    if CRYPTO_PRIVATE_CHAT_ID != 0 and m.chat.id == CRYPTO_PRIVATE_CHAT_ID:
        if any(k in txt for k in ["btc", "eth", "ခရစ်တို", "crypto"]):
            try:
                bot.reply_to(m, "⏳ Binance မှ BTC & ETH ဒေတာနှင့် သတင်းများ စုဆောင်းသုံးသပ်နေပါသည်...")
                report = generate_btc_eth_ai_report()
                bot.send_message(m.chat.id, report)
            except Exception as e:
                bot.reply_to(m, f"⚠️ Error: {e}")
            return

    if any(kw in txt for kw in ["mops", "singapore", "ဆီဈေး"]):
        current_market_cache["last_mops_text"] = m.text
    if "ဈေးနှုန်း" in m.text or "ဈေး" in m.text:
        try:
            bot.reply_to(m, generate_telegram_msg())
        except Exception:
            pass

def polling_worker():
    print("Polling worker started...", flush=True)
    try:
        bot.delete_webhook(drop_pending_updates=True)
    except Exception as e:
        print(f"delete_webhook error: {e}", flush=True)

    try:
        me = bot.get_me()
        print(f"Connected to Telegram Bot: @{me.username} (id={me.id})", flush=True)
    except Exception as e:
        print(f"Telegram get_me error: {e}", flush=True)

    if CRYPTO_PRIVATE_CHAT_ID != 0:
        try:
            bot.send_message(CRYPTO_PRIVATE_CHAT_ID, "🟢 Bot Auto-Started! Live BTC & ETH Report ပို့နေပါသည်...")
            report = generate_btc_eth_ai_report()
            bot.send_message(CRYPTO_PRIVATE_CHAT_ID, report)
            print("Auto startup BTC/ETH report sent.", flush=True)
        except Exception as e:
            print(f"Auto startup notify error: {e}", flush=True)

    print("Starting Telegram polling...", flush=True)
    while True:
        try:
            bot.polling(none_stop=True, interval=2, timeout=30)
        except Exception as e:
            err_str = str(e)
            if "409" in err_str or "Conflict" in err_str:
                print("409 Conflict detected — waiting 10s for other getUpdates instance to release...", flush=True)
                time.sleep(10)
            else:
                print(f"Bot polling crash, restarting...: {e}", flush=True)
                time.sleep(5)

def dashboard_loop():
    while True:
        update_dashboard_data()
        time.sleep(300)

def telegram_loop():
    while True:
        try:
            update_dashboard_data()
            current_market_cache["ai_news"] = update_ai_analysis(current_market_cache["prices"])
            msg = generate_telegram_msg()
            try:
                bot.send_message(GROUP_CHAT_ID, msg)
                print("Telegram Oil Group update sent.", flush=True)
            except Exception as e:
                print(f"Telegram oil broadcast error: {e}", flush=True)
            post_to_facebook_page(msg)
        except Exception as e:
            print(f"Telegram loop error: {e}", flush=True)
        time.sleep(28800)

def crypto_ai_loop():
    while True:
        try:
            if CRYPTO_PRIVATE_CHAT_ID != 0:
                report = generate_btc_eth_ai_report()
                bot.send_message(CRYPTO_PRIVATE_CHAT_ID, report)
                print("Private Crypto AI report sent.", flush=True)
        except Exception as e:
            print(f"Crypto AI loop error: {e}", flush=True)
        time.sleep(14400)

def start_background_services():
    threading.Thread(target=polling_worker, daemon=True).start()
    threading.Thread(target=dashboard_loop, daemon=True).start()
    threading.Thread(target=telegram_loop, daemon=True).start()
    threading.Thread(target=crypto_ai_loop, daemon=True).start()

start_background_services()

if __name__ == "__main__":
    app.run(host='0.0.0.0', port=int(os.environ.get("PORT", 10000)))
