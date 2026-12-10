import time
import requests
import threading
import os
import xml.etree.ElementTree as ET
from flask import Flask, render_template_string, jsonify
import telebot
import google.generativeai as genai

app = Flask('')

# ======= [ CONFIGURATION - TOKENS & KEYS ] =======
TG_TOKEN = "9247143136:AAFOnZ0KAUL0P4OKzjpdH1dc1ODx1P0xsyo"
GROUP_CHAT_ID = int(os.getenv("GROUP_CHAT_ID", "-1003940722388"))
CRYPTO_PRIVATE_CHAT_ID = int(os.getenv("CRYPTO_PRIVATE_CHAT_ID", "1553473784"))
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "AQ.Ab8RN6K5cRbvxjQPe6adgTp70A0BXd8KanVSF7dHqnnueOJXifQ")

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
    "crypto": {
        "BTC": "$0.00", "BTC_CHG": "0.00%",
        "ETH": "$0.00", "ETH_CHG": "0.00%"
    },
    "last_update": "N/A",
    "wti_gauge": 65,
    "brent_gauge": 68,
    "mogas_gauge": 60,
    "diesel_gauge": 65,
    "headlines": [],
    "ai_news": "● ကမ္ဘာ့ရေနံဈေးကွက်သတင်းများကို စုဆောင်းနေပါသည်...",
    "last_mops_text": "10-Dec-2026 Singapore MOPS Price Tracked | RON 92 & Diesel 10PPM Active.",
    "admin_intel": ADMIN_MESSAGE
}

DASHBOARD_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>⚡ Kyaw Gyi Energy & Crypto Intelligence Hub</title>
    <script src="https://cdn.jsdelivr.net/npm/apexcharts"></script>
    <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;600;700;800&display=swap" rel="stylesheet">
    <style>
        :root {
            --bg-dark: #060913;
            --card-bg: rgba(15, 23, 42, 0.78);
            --card-border: rgba(56, 189, 248, 0.18);
            --accent-cyan: #38bdf8;
            --accent-gold: #fbbf24;
            --accent-emerald: #10b981;
            --accent-rose: #f43f5e;
            --text-main: #f8fafc;
            --text-muted: #94a3b8;
        }
        * { margin: 0; padding: 0; box-sizing: border-box; font-family: 'Plus Jakarta Sans', sans-serif; }
        body {
            background: radial-gradient(circle at 15% 15%, rgba(14, 165, 233, 0.14), transparent 35%),
                        radial-gradient(circle at 85% 20%, rgba(168, 85, 247, 0.12), transparent 35%),
                        var(--bg-dark);
            color: var(--text-main);
            min-height: 100vh;
            padding: 20px 14px 40px;
        }
        .container { max-width: 1240px; margin: 0 auto; }
        .hero {
            background: linear-gradient(135deg, rgba(15, 23, 42, 0.9), rgba(30, 41, 59, 0.75));
            border: 1px solid var(--card-border);
            border-radius: 20px;
            padding: 24px 20px;
            text-align: center;
            box-shadow: 0 20px 45px rgba(0, 0, 0, 0.45);
            backdrop-filter: blur(14px);
            margin-bottom: 22px;
        }
        .live-pill {
            display: inline-flex;
            align-items: center;
            gap: 8px;
            background: rgba(16, 185, 129, 0.14);
            border: 1px solid rgba(16, 185, 129, 0.4);
            color: #34d399;
            padding: 5px 14px;
            border-radius: 999px;
            font-size: 0.75rem;
            font-weight: 800;
            letter-spacing: 0.6px;
            margin-bottom: 10px;
        }
        .dot {
            width: 8px; height: 8px; border-radius: 50%;
            background: #10b981;
            box-shadow: 0 0 10px #10b981;
            animation: pulse 1.6s infinite;
        }
        @keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.35; } }
        h1 {
            font-size: 1.7rem;
            font-weight: 800;
            background: linear-gradient(90deg, #38bdf8, #a78bfa, #fbbf24);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }
        .greeting { color: var(--accent-gold); font-size: 0.98rem; font-weight: 700; margin-top: 6px; display: block; }
        .sync-row {
            margin-top: 10px;
            display: inline-flex;
            align-items: center;
            gap: 12px;
            flex-wrap: wrap;
            justify-content: center;
            font-size: 0.8rem;
            color: var(--text-muted);
        }
        .refresh-btn {
            background: rgba(56, 189, 248, 0.15);
            color: var(--accent-cyan);
            border: 1px solid rgba(56, 189, 248, 0.4);
            padding: 4px 12px;
            border-radius: 8px;
            font-weight: 700;
            cursor: pointer;
            transition: 0.2s;
        }
        .refresh-btn:hover { background: rgba(56, 189, 248, 0.28); }
        .section-heading {
            font-size: 0.9rem;
            font-weight: 800;
            color: var(--accent-cyan);
            letter-spacing: 0.8px;
            text-transform: uppercase;
            margin: 22px 0 12px;
            display: flex;
            align-items: center;
            gap: 8px;
        }
        .grid-4 { display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; }
        .grid-2 { display: grid; grid-template-columns: repeat(2, 1fr); gap: 14px; }
        .grid-3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; }
        .glass-card {
            background: var(--card-bg);
            border: 1px solid var(--card-border);
            border-radius: 16px;
            padding: 18px;
            backdrop-filter: blur(12px);
            box-shadow: 0 10px 25px rgba(0, 0, 0, 0.28);
            transition: transform 0.2s ease, border-color 0.2s ease;
        }
        .glass-card:hover { transform: translateY(-2px); border-color: rgba(56, 189, 248, 0.42); }
        .metric-label { font-size: 0.78rem; color: var(--text-muted); font-weight: 700; text-transform: uppercase; margin-bottom: 8px; }
        .metric-value { font-size: 1.55rem; font-weight: 800; color: #fff; margin-bottom: 10px; }
        .badge {
            display: inline-block; padding: 4px 12px; border-radius: 999px;
            font-size: 0.72rem; font-weight: 800;
        }
        .badge-up { background: rgba(16, 185, 129, 0.18); color: #34d399; border: 1px solid rgba(16, 185, 129, 0.4); }
        .badge-down { background: rgba(244, 63, 94, 0.18); color: #fb7185; border: 1px solid rgba(244, 63, 94, 0.4); }
        .gauge-box { text-align: center; padding: 14px; }
        .gauge-title { font-size: 0.82rem; font-weight: 700; color: var(--text-muted); margin-bottom: 4px; }
        .news-title {
            font-size: 0.88rem; font-weight: 800; margin-bottom: 12px;
            padding-bottom: 8px; border-bottom: 1px solid rgba(148, 163, 184, 0.16);
        }
        .news-body { font-size: 0.9rem; line-height: 1.75; color: #e2e8f0; white-space: pre-line; }
        .headline-item {
            padding: 9px 12px;
            border-radius: 10px;
            background: rgba(2, 6, 23, 0.55);
            border-left: 3px solid var(--accent-cyan);
            margin-bottom: 8px;
            font-size: 0.85rem;
            color: #cbd5e1;
        }
        footer {
            margin-top: 26px;
            text-align: center;
            padding: 14px;
            border-radius: 14px;
            background: rgba(244, 63, 94, 0.08);
            border: 1px solid rgba(244, 63, 94, 0.25);
            color: #fda4af;
            font-size: 0.82rem;
            font-weight: 700;
        }
        @media (max-width: 960px) {
            .grid-4 { grid-template-columns: repeat(2, 1fr); }
            .grid-3 { grid-template-columns: 1fr; }
        }
        @media (max-width: 600px) {
            .grid-4, .grid-2 { grid-template-columns: 1fr; }
            h1 { font-size: 1.35rem; }
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="hero">
            <div class="live-pill"><span class="dot"></span> LIVE INTELLIGENCE STREAM</div>
            <h1>Kyaw Gyi Energy & Crypto Hub</h1>
            <span class="greeting">(မင်္ဂလာရှိသောနေ့လေးဖြစ်ပါစေ)</span>
            <div class="sync-row">
                <span>🕒 Last Sync: <strong id="syncTime">{{ data.last_update }}</strong></span>
                <button class="refresh-btn" onclick="refreshData()">↻ Refresh Now</button>
            </div>
        </div>

        <div class="section-heading">🛢 Global Crude & Singapore MOPS Prices</div>
        <div class="grid-4">
            <div class="glass-card">
                <div class="metric-label">WTI Crude Oil</div>
                <div class="metric-value" id="wtiPrice">{{ data.display_prices.WTI }}</div>
                <span class="badge {{ 'badge-up' if data.trends.WTI == 'up' else 'badge-down' }}">{{ 'BUY ▲' if data.trends.WTI == 'up' else 'SELL ▼' }}</span>
            </div>
            <div class="glass-card">
                <div class="metric-label">Brent Crude Oil</div>
                <div class="metric-value" id="brentPrice">{{ data.display_prices.BRENT }}</div>
                <span class="badge {{ 'badge-up' if data.trends.BRENT == 'up' else 'badge-down' }}">{{ 'BUY ▲' if data.trends.BRENT == 'up' else 'SELL ▼' }}</span>
            </div>
            <div class="glass-card">
                <div class="metric-label">MOPS MOGAS (RON 92)</div>
                <div class="metric-value" style="color:#38bdf8;">{{ data.mops_display.MOGAS }}</div>
                <span class="badge badge-up">{{ data.mops_signals.MOGAS }}</span>
            </div>
            <div class="glass-card">
                <div class="metric-label">MOPS DIESEL 10PPM</div>
                <div class="metric-value" style="color:#38bdf8;">{{ data.mops_display.GASOLINE }}</div>
                <span class="badge badge-up">{{ data.mops_signals.GASOLINE }}</span>
            </div>
        </div>

        <div class="section-heading">💎 Live Crypto Pulse (Binance)</div>
        <div class="grid-2">
            <div class="glass-card">
                <div class="metric-label">Bitcoin (BTC / USDT)</div>
                <div class="metric-value" id="btcPrice">{{ data.crypto.BTC }}</div>
                <span class="badge badge-up" id="btcChg">{{ data.crypto.BTC_CHG }}</span>
            </div>
            <div class="glass-card">
                <div class="metric-label">Ethereum (ETH / USDT)</div>
                <div class="metric-value" id="ethPrice">{{ data.crypto.ETH }}</div>
                <span class="badge badge-up" id="ethChg">{{ data.crypto.ETH_CHG }}</span>
            </div>
        </div>

        <div class="section-heading">📈 Market Sentiment Gauges</div>
        <div class="grid-4">
            <div class="glass-card gauge-box"><div class="gauge-title">🛢 WTI Sentiment</div><div id="wtiGauge"></div></div>
            <div class="glass-card gauge-box"><div class="gauge-title">🔥 Brent Sentiment</div><div id="brentGauge"></div></div>
            <div class="glass-card gauge-box"><div class="gauge-title">⛽ MOGAS Outlook</div><div id="mogasGauge"></div></div>
            <div class="glass-card gauge-box"><div class="gauge-title">🚛 DIESEL Outlook</div><div id="dieselGauge"></div></div>
        </div>

        <div class="section-heading">📰 Market Briefings & Latest Headlines</div>
        <div class="grid-3">
            <div class="glass-card" style="border-color: rgba(251, 191, 36, 0.35);">
                <div class="news-title" style="color:#fbbf24;">✍️ ADMIN INTEL & OUTLOOK</div>
                <div class="news-body" style="color:#fde68a;">{{ data.admin_intel }}</div>
            </div>
            <div class="glass-card">
                <div class="news-title" style="color:#38bdf8;">📊 MARKET BRIEFING & ANALYSIS</div>
                <div class="news-body" id="aiNews">{{ data.ai_news }}</div>
            </div>
            <div class="glass-card">
                <div class="news-title" style="color:#34d399;">📢 MOPS & LIVE HEADLINES</div>
                <div class="news-body" style="margin-bottom:10px; font-size:0.84rem; color:#a7f3d0;">{{ data.last_mops_text }}</div>
                <div id="headlinesBox">
                    {% for h in data.headlines %}
                        <div class="headline-item">{{ h }}</div>
                    {% endfor %}
                </div>
            </div>
        </div>

        <footer>⚠️ အရောင်းအဝယ်မပြုလုပ်ပါ သတင်းအချက်အလက်တင်ပြခြင်းပါ</footer>
    </div>

    <script>
        function makeGauge(selector, val) {
            return new ApexCharts(document.querySelector(selector), {
                series: [val],
                chart: { type: 'radialBar', height: 145, sparkline: { enabled: true } },
                plotOptions: {
                    radialBar: {
                        startAngle: -90, endAngle: 90,
                        track: { background: '#1e293b', strokeWidth: '78%' },
                        dataLabels: {
                            name: { show: false },
                            value: {
                                offsetY: -4, fontSize: '13px', fontWeight: 800, color: '#ffffff',
                                formatter: function(v) { return v >= 50 ? 'Bullish' : 'Bearish'; }
                            }
                        }
                    }
                },
                fill: { colors: [val >= 50 ? '#10b981' : '#f43f5e'] },
                theme: { mode: 'dark' }
            });
        }
        makeGauge("#wtiGauge", {{ data.wti_gauge }}).render();
        makeGauge("#brentGauge", {{ data.brent_gauge }}).render();
        makeGauge("#mogasGauge", {{ data.mogas_gauge }}).render();
        makeGauge("#dieselGauge", {{ data.diesel_gauge }}).render();

        async function refreshData() {
            try {
                const res = await fetch('/api/market');
                const d = await res.json();
                document.getElementById('syncTime').innerText = d.last_update;
                document.getElementById('wtiPrice').innerText = d.display_prices.WTI;
                document.getElementById('brentPrice').innerText = d.display_prices.BRENT;
                document.getElementById('btcPrice').innerText = d.crypto.BTC;
                document.getElementById('btcChg').innerText = d.crypto.BTC_CHG;
                document.getElementById('ethPrice').innerText = d.crypto.ETH;
                document.getElementById('ethChg').innerText = d.crypto.ETH_CHG;
                document.getElementById('aiNews').innerText = d.ai_news;
            } catch (e) {}
        }
        setInterval(refreshData, 60000);
    </script>
</body>
</html>
"""

@app.route('/')
def home():
    return render_template_string(DASHBOARD_HTML, data=current_market_cache)

@app.route('/api/market')
def api_market():
    return jsonify(current_market_cache)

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

def fetch_oil_headlines() -> list:
    headlines = []
    feeds = [
        "https://www.cnbc.com/id/19832390/device/rss/rss.html",
        "https://feeds.finance.yahoo.com/rss/2.0/headline?s=CL=F,BZ=F&region=US&lang=en-US",
        "https://www.investing.com/rss/news_301.rss"
    ]
    for url in feeds:
        try:
            res = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=6)
            root = ET.fromstring(res.content)
            for item in root.findall('.//item')[:3]:
                title_el = item.find('title')
                if title_el is not None and title_el.text:
                    t = title_el.text.strip()
                    if t and t not in headlines:
                        headlines.append(t)
        except Exception:
            continue
    return headlines[:5]

def update_ai_analysis(prices):
    headlines = fetch_oil_headlines()
    current_market_cache["headlines"] = headlines
    raw_news = " | ".join(headlines) if headlines else "Crude oil and refined fuel markets are adjusting to supply and demand signals."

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
        return text.replace("**", "").replace("__", "")

    wti_val = prices["WTI"]
    brent_val = prices["BRENT"]
    spread = round(brent_val - wti_val, 2)
    fallback_lines = [
        f"● လက်ရှိ WTI ရေနံစိမ်းဈေးမှာ ${wti_val:,.2f} နှင့် Brent ဈေးမှာ ${brent_val:,.2f} ဖြစ်ပြီး Spread ${spread:,.2f} ရှိနေပါသည်။",
        f"● Singapore MOPS MOGAS (${MOPS_N1B2_PRICE:,.2f}) နှင့် DIESEL 10PPM (${MOPS_SGB2_PRICE:,.2f}) ဈေးနှုန်းများကို ဆက်လက်စောင့်ကြည့်နေပါသည်။",
    ]
    if headlines:
        fallback_lines.append(f"● လတ်တလော နိုင်ငံတကာစွမ်းအင်သတင်း - {headlines[0]}")
    else:
        fallback_lines.append("● နိုင်ငံတကာစွမ်းအင်လိုအပ်ချက်နှင့် ထုတ်လုပ်မှုအခြေအနေများကို စောင့်ကြည့်ရပါမည်။")
    return "\n".join(fallback_lines)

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

    current_market_cache["crypto"] = {
        "BTC": f"${btc['price']:,.2f}",
        "BTC_CHG": f"{btc['change_24h']:+}%",
        "ETH": f"${eth['price']:,.2f}",
        "ETH_CHG": f"{eth['change_24h']:+}%"
    }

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
        btc_bias = "Bullish" if btc["sma_7_4h"] >= btc["sma_14_4h"] else "Bearish"
        eth_bias = "Bullish" if eth["sma_7_4h"] >= eth["sma_14_4h"] else "Bearish"
        ai_summary = (
            "1. 📰 သတင်းနှင့် ဈေးကွက်အနှစ်ချုပ်:\n"
            f"● BTC (${btc['price']:,.2f}, {btc['change_24h']:+}%) နှင့် ETH (${eth['price']:,.2f}, {eth['change_24h']:+}%) ဈေးကွက်များ လှုပ်ရှားနေပါသည်။\n"
            f"● လတ်တလော သတင်းများ - {news[:140]}\n\n"
            "2. ⚖️ အရောင်း/အဝယ် အခြေအနေ:\n"
            f"● BTC 4H Buy/Sell: {btc['buy_pressure_pct']}% / {btc['sell_pressure_pct']}% (SMA7: ${btc['sma_7_4h']:,.2f} vs SMA14: ${btc['sma_14_4h']:,.2f})\n"
            f"● ETH 4H Buy/Sell: {eth['buy_pressure_pct']}% / {eth['sell_pressure_pct']}% (SMA7: ${eth['sma_7_4h']:,.2f} vs SMA14: ${eth['sma_14_4h']:,.2f})\n\n"
            "3. 🔮 ဈေးအတက်/အကျ ခန့်မှန်းသုံးသပ်ချက်:\n"
            f"● BTC: Support ${btc['low_24h']:,.2f} | Resistance ${btc['high_24h']:,.2f} ({btc_bias})\n"
            f"● ETH: Support ${eth['low_24h']:,.2f} | Resistance ${eth['high_24h']:,.2f} ({eth_bias})"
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
        f"📰 **Market Analysis & News:**\n{current_market_cache['ai_news']}\n\n"
        f"🕒 Sync: {current_market_cache['last_update']}\n\n"
        "⚠️ **အရောင်းအဝယ်မပြုလုပ်ပါ သတင်းအချက်အလက်တင်ပြခြင်းပါ**"
    )

@bot.message_handler(commands=['start', 'btc', 'eth', 'crypto', 'oil', 'mops', 'ping'])
def handle_commands(m):
    txt = (m.text or "").strip().lower()
    if txt.startswith("/ping"):
        bot.reply_to(m, f"✅ Bot Active! Chat ID: {m.chat.id}")
        return
    if txt.startswith("/start"):
        bot.reply_to(m, "✅ Bot Active! /eth, /btc, သို့မဟုတ် /oil ရိုက်ပို့ပြီး ကြည့်နိုင်ပါတယ်။")
        return
    if txt.startswith("/oil") or txt.startswith("/mops"):
        update_dashboard_data()
        current_market_cache["ai_news"] = update_ai_analysis(current_market_cache["prices"])
        bot.send_message(m.chat.id, generate_telegram_msg())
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
    if "ဈေးနှုန်း" in m.text or "ဈေး" in m.text or "ဆီ" in m.text:
        try:
            update_dashboard_data()
            current_market_cache["ai_news"] = update_ai_analysis(current_market_cache["prices"])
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
