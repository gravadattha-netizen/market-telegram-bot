import time
import re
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
GROUP_CHAT_ID = int(os.getenv("GROUP_CHAT_ID", "0"))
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
# 💵 [ MANUAL MOPS INPUT ] - MOPs Mogas နှင့် MOPs Gasoline ဈေးထည့်ရန်
# =========================================================
MOPS_MOGAS_PRICE = 95.70
MOPS_GASOLINE_PRICE = 128.26
MOPS_MOGAS_TREND = "up"      # "up" = အစိမ်း (▲), "down" = အနီ (▼)
MOPS_GASOLINE_TREND = "up"   # "up" = အစိမ်း (▲), "down" = အနီ (▼)
# =========================================================

current_market_cache = {
    "prices": {"WTI": 71.70, "BRENT": 76.00},
    "display_prices": {"WTI": "$71.70", "BRENT": "$76.00"},
    "trends": {"WTI": "up", "BRENT": "up"},
    "mops_prices": {"MOGAS": MOPS_MOGAS_PRICE, "GASOLINE": MOPS_GASOLINE_PRICE},
    "mops_display": {
        "MOGAS": f"${MOPS_MOGAS_PRICE:,.2f}",
        "GASOLINE": f"${MOPS_GASOLINE_PRICE:,.2f}"
    },
    "mops_trends": {
        "MOGAS": MOPS_MOGAS_TREND,
        "GASOLINE": MOPS_GASOLINE_TREND
    },
    "crypto": {
        "BTC": "$0.00", "BTC_CHG": "+0.00%", "BTC_TREND": "up",
        "ETH": "$0.00", "ETH_CHG": "+0.00%", "ETH_TREND": "up"
    },
    "last_update": "N/A",
    "wti_gauge": 65,
    "brent_gauge": 68,
    "mogas_gauge": 60,
    "gasoline_gauge": 65,
    "headlines": [],
    "ai_news": "● ကမ္ဘာ့ရေနံဈေးကွက်သတင်းများကို စုဆောင်းနေပါသည်...",
    "binance_ai_mm": "● Binance AI Report ဘာသာပြန်နှင့် သုံးသပ်ချက်များကို အလိုအလျောက် စီစဉ်နေပါသည်...",
    "last_mops_text": "MOPs Mogas & MOPs Gasoline Live Tracking Active.",
    "admin_output": ADMIN_MESSAGE
}

DASHBOARD_HTML = """
<!DOCTYPE html>
<html lang="my">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0">
    <title>ဖိုင်နရှယ်မားကပ် လိုက်ဖ် | 8K Market Intelligence</title>
    <script src="https://cdn.jsdelivr.net/npm/apexcharts"></script>
    <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;600;700;800&display=swap" rel="stylesheet">
    <style>
        :root {
            --bg-8k: #03050a;
            --surface-8k: #090e1a;
            --card-8k: rgba(12, 19, 36, 0.92);
            --border-8k: rgba(99, 179, 237, 0.24);
            --emerald-8k: #00f59b;
            --emerald-bg: rgba(0, 245, 155, 0.14);
            --crimson-8k: #ff3366;
            --crimson-bg: rgba(255, 51, 102, 0.16);
            --cyan-8k: #00e5ff;
            --gold-8k: #ffd166;
            --violet-8k: #b57bff;
            --text-8k: #ffffff;
            --muted-8k: #9fb0cc;
        }
        * { margin: 0; padding: 0; box-sizing: border-box; font-family: 'Plus Jakarta Sans', sans-serif; }
        body {
            background:
                radial-gradient(circle at 12% 10%, rgba(0, 229, 255, 0.14), transparent 34%),
                radial-gradient(circle at 88% 12%, rgba(181, 123, 255, 0.14), transparent 34%),
                radial-gradient(circle at 50% 90%, rgba(0, 245, 155, 0.08), transparent 40%),
                var(--bg-8k);
            color: var(--text-8k);
            min-height: 100vh;
            padding: 18px 12px 44px;
            -webkit-font-smoothing: antialiased;
        }
        .wrap { max-width: 1320px; margin: 0 auto; width: 100%; }

        /* 8K Header Banner */
        .banner-8k {
            background: linear-gradient(145deg, rgba(13, 22, 43, 0.96), rgba(7, 11, 22, 0.98));
            border: 1px solid rgba(0, 229, 255, 0.35);
            border-radius: 22px;
            padding: 24px 18px;
            text-align: center;
            box-shadow: 0 24px 60px rgba(0, 0, 0, 0.7), inset 0 1px 0 rgba(255, 255, 255, 0.08);
            margin-bottom: 22px;
        }
        .live-tag {
            display: inline-flex; align-items: center; gap: 8px;
            padding: 6px 15px; border-radius: 999px;
            background: var(--emerald-bg); border: 1px solid rgba(0, 245, 155, 0.45);
            color: var(--emerald-8k); font-size: 0.74rem; font-weight: 800; letter-spacing: 0.8px;
            margin-bottom: 10px;
        }
        .live-dot {
            width: 8px; height: 8px; border-radius: 50%;
            background: var(--emerald-8k); box-shadow: 0 0 12px var(--emerald-8k);
            animation: blink8k 1.4s infinite;
        }
        @keyframes blink8k { 0%, 100% { opacity: 1; } 50% { opacity: 0.3; } }
        .main-title {
            font-size: 1.85rem; font-weight: 800; letter-spacing: 0.3px;
            background: linear-gradient(90deg, #ffffff 0%, #00e5ff 48%, #ffd166 100%);
            -webkit-background-clip: text; -webkit-text-fill-color: transparent;
        }
        .sub-greet { display: block; margin-top: 6px; color: var(--gold-8k); font-weight: 700; font-size: 0.96rem; }
        .meta-bar {
            margin-top: 12px; display: flex; flex-wrap: wrap; justify-content: center; align-items: center; gap: 10px;
            font-size: 0.8rem; color: var(--muted-8k);
        }
        .btn-sync {
            background: rgba(0, 229, 255, 0.14); color: var(--cyan-8k);
            border: 1px solid rgba(0, 229, 255, 0.45); border-radius: 9px;
            padding: 5px 13px; font-weight: 800; font-size: 0.78rem; cursor: pointer;
        }
        .btn-sync:hover { background: rgba(0, 229, 255, 0.25); }

        .sec-title {
            margin: 22px 0 12px;
            font-size: 0.88rem; font-weight: 800; letter-spacing: 0.8px; text-transform: uppercase;
            color: var(--cyan-8k); display: flex; align-items: center; gap: 8px;
        }

        /* Grids - Mobile First */
        .grid-6 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; }
        .grid-4 { display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; }
        .grid-2 { display: grid; grid-template-columns: repeat(2, 1fr); gap: 14px; }

        .card-8k {
            background: var(--card-8k);
            border: 1px solid var(--border-8k);
            border-radius: 18px;
            padding: 18px;
            box-shadow: 0 14px 32px rgba(0, 0, 0, 0.45);
            transition: transform 0.2s ease, border-color 0.2s ease;
        }
        .card-8k:hover { transform: translateY(-2px); border-color: rgba(0, 229, 255, 0.55); }

        /* Color-coded asset cards */
        .asset-wti { border-top: 3px solid #00e5ff; }
        .asset-brent { border-top: 3px solid #38bdf8; }
        .asset-mogas { border-top: 3px solid #ffd166; }
        .asset-gasoline { border-top: 3px solid #ff9f1c; }
        .asset-btc { border-top: 3px solid #f7931a; }
        .asset-eth { border-top: 3px solid #b57bff; }

        .asset-top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; gap: 8px; }
        .asset-name { font-size: 0.84rem; font-weight: 800; color: var(--muted-8k); text-transform: uppercase; }
        .asset-tag { font-size: 0.68rem; font-weight: 800; padding: 3px 8px; border-radius: 6px; background: rgba(255,255,255,0.06); color: #cbd5e1; }

        .price-8k { font-size: 1.55rem; font-weight: 800; margin-bottom: 12px; letter-spacing: -0.3px; }
        .price-up { color: var(--emerald-8k); text-shadow: 0 0 18px rgba(0, 245, 155, 0.22); }
        .price-down { color: var(--crimson-8k); text-shadow: 0 0 18px rgba(255, 51, 102, 0.25); }

        .sign-pill {
            display: inline-flex; align-items: center; gap: 6px;
            padding: 5px 12px; border-radius: 999px;
            font-size: 0.74rem; font-weight: 800;
        }
        .sign-up { background: var(--emerald-bg); color: var(--emerald-8k); border: 1px solid rgba(0, 245, 155, 0.45); }
        .sign-down { background: var(--crimson-bg); color: var(--crimson-8k); border: 1px solid rgba(255, 51, 102, 0.45); }

        /* Dedicated Binance AI Translation & Admin Output Cards */
        .panel-head {
            font-size: 0.92rem; font-weight: 800; margin-bottom: 12px;
            padding-bottom: 9px; border-bottom: 1px solid rgba(148, 163, 184, 0.18);
            display: flex; align-items: center; justify-content: space-between; gap: 8px;
        }
        .panel-text {
            font-size: 0.9rem; line-height: 1.8; color: #f1f5f9;
            white-space: pre-line; word-break: break-word;
        }
        .admin-box-8k {
            border: 1px solid rgba(255, 209, 102, 0.45);
            background: linear-gradient(160deg, rgba(36, 28, 10, 0.55), rgba(12, 19, 36, 0.94));
        }
        .binance-box-8k {
            border: 1px solid rgba(181, 123, 255, 0.45);
            background: linear-gradient(160deg, rgba(25, 15, 45, 0.58), rgba(12, 19, 36, 0.94));
        }
        .gauge-8k { text-align: center; padding: 14px; }
        .gauge-lbl { font-size: 0.8rem; font-weight: 700; color: var(--muted-8k); margin-bottom: 4px; }

        .foot-8k {
            margin-top: 26px; text-align: center; padding: 14px;
            border-radius: 14px; background: var(--crimson-bg);
            border: 1px solid rgba(255, 51, 102, 0.35); color: #ff9eb5;
            font-size: 0.82rem; font-weight: 800;
        }

        @media (max-width: 1024px) {
            .grid-6 { grid-template-columns: repeat(2, 1fr); }
            .grid-4 { grid-template-columns: repeat(2, 1fr); }
            .grid-2 { grid-template-columns: 1fr; }
        }
        @media (max-width: 560px) {
            body { padding: 12px 10px 36px; }
            .main-title { font-size: 1.38rem; }
            .grid-6, .grid-4, .grid-2 { grid-template-columns: 1fr; gap: 11px; }
            .price-8k { font-size: 1.42rem; }
            .card-8k { padding: 15px; border-radius: 15px; }
        }
    </style>
</head>
<body>
    <div class="wrap">
        <div class="banner-8k">
            <div class="live-tag"><span class="live-dot"></span> 8K LIVE FEED</div>
            <h1 class="main-title">ဖိုင်နရှယ်မားကပ် လိုက်ဖ်</h1>
            <span class="sub-greet">(မင်္ဂလာရှိသောနေ့လေးဖြစ်ပါစေ)</span>
            <div class="meta-bar">
                <span>🕒 Last Sync: <strong id="syncTime">{{ data.last_update }}</strong></span>
                <button class="btn-sync" onclick="syncAll()">↻ Update Now</button>
            </div>
        </div>

        <!-- 6 Core Assets: WTI, Brent, MOPs Mogas, MOPs Gasoline, BTC, ETH -->
        <div class="sec-title">💹 WTI • Brent • MOPs Mogas • MOPs Gasoline • BTC • ETH</div>
        <div class="grid-6">
            <!-- 1. WTI -->
            <div class="card-8k asset-wti">
                <div class="asset-top">
                    <span class="asset-name">WTI</span>
                    <span class="asset-tag">CRUDE OIL</span>
                </div>
                <div class="price-8k {{ 'price-up' if data.trends.WTI == 'up' else 'price-down' }}" id="wtiVal">{{ data.display_prices.WTI }}</div>
                <span class="sign-pill {{ 'sign-up' if data.trends.WTI == 'up' else 'sign-down' }}" id="wtiSign">
                    {{ '▲ တက် (BUY)' if data.trends.WTI == 'up' else '▼ ကျ (SELL)' }}
                </span>
            </div>

            <!-- 2. Brent -->
            <div class="card-8k asset-brent">
                <div class="asset-top">
                    <span class="asset-name">Brent</span>
                    <span class="asset-tag">CRUDE OIL</span>
                </div>
                <div class="price-8k {{ 'price-up' if data.trends.BRENT == 'up' else 'price-down' }}" id="brentVal">{{ data.display_prices.BRENT }}</div>
                <span class="sign-pill {{ 'sign-up' if data.trends.BRENT == 'up' else 'sign-down' }}" id="brentSign">
                    {{ '▲ တက် (BUY)' if data.trends.BRENT == 'up' else '▼ ကျ (SELL)' }}
                </span>
            </div>

            <!-- 3. MOPs Mogas -->
            <div class="card-8k asset-mogas">
                <div class="asset-top">
                    <span class="asset-name">MOPs Mogas</span>
                    <span class="asset-tag">RON 92</span>
                </div>
                <div class="price-8k {{ 'price-up' if data.mops_trends.MOGAS == 'up' else 'price-down' }}" id="mogasVal">{{ data.mops_display.MOGAS }}</div>
                <span class="sign-pill {{ 'sign-up' if data.mops_trends.MOGAS == 'up' else 'sign-down' }}" id="mogasSign">
                    {{ '▲ တက်' if data.mops_trends.MOGAS == 'up' else '▼ ကျ' }}
                </span>
            </div>

            <!-- 4. MOPs Gasoline -->
            <div class="card-8k asset-gasoline">
                <div class="asset-top">
                    <span class="asset-name">MOPs Gasoline</span>
                    <span class="asset-tag">FUEL / 10PPM</span>
                </div>
                <div class="price-8k {{ 'price-up' if data.mops_trends.GASOLINE == 'up' else 'price-down' }}" id="gasolineVal">{{ data.mops_display.GASOLINE }}</div>
                <span class="sign-pill {{ 'sign-up' if data.mops_trends.GASOLINE == 'up' else 'sign-down' }}" id="gasolineSign">
                    {{ '▲ တက်' if data.mops_trends.GASOLINE == 'up' else '▼ ကျ' }}
                </span>
            </div>

            <!-- 5. BTC -->
            <div class="card-8k asset-btc">
                <div class="asset-top">
                    <span class="asset-name">BTC</span>
                    <span class="asset-tag">BITCOIN / USDT</span>
                </div>
                <div class="price-8k {{ 'price-up' if data.crypto.BTC_TREND == 'up' else 'price-down' }}" id="btcVal">{{ data.crypto.BTC }}</div>
                <span class="sign-pill {{ 'sign-up' if data.crypto.BTC_TREND == 'up' else 'sign-down' }}" id="btcSign">
                    {{ '▲ ' if data.crypto.BTC_TREND == 'up' else '▼ ' }}{{ data.crypto.BTC_CHG }}
                </span>
            </div>

            <!-- 6. ETH -->
            <div class="card-8k asset-eth">
                <div class="asset-top">
                    <span class="asset-name">ETH</span>
                    <span class="asset-tag">ETHEREUM / USDT</span>
                </div>
                <div class="price-8k {{ 'price-up' if data.crypto.ETH_TREND == 'up' else 'price-down' }}" id="ethVal">{{ data.crypto.ETH }}</div>
                <span class="sign-pill {{ 'sign-up' if data.crypto.ETH_TREND == 'up' else 'sign-down' }}" id="ethSign">
                    {{ '▲ ' if data.crypto.ETH_TREND == 'up' else '▼ ' }}{{ data.crypto.ETH_CHG }}
                </span>
            </div>
        </div>

        <!-- Dedicated Placement: Binance AI Report Translation & Admin Output -->
        <div class="sec-title">🧠 Binance AI Report ဘာသာပြန် နှင့် Admin Output</div>
        <div class="grid-2">
            <div class="card-8k binance-box-8k">
                <div class="panel-head" style="color: var(--violet-8k);">
                    <span>🌐 BINANCE AI REPORT ဘာသာပြန်</span>
                    <span class="asset-tag">AUTO 4H</span>
                </div>
                <div class="panel-text" id="binanceMmBox">{{ data.binance_ai_mm }}</div>
            </div>

            <div class="card-8k admin-box-8k">
                <div class="panel-head" style="color: var(--gold-8k);">
                    <span>✍️ ADMIN OUTPUT</span>
                    <span class="asset-tag">OFFICIAL</span>
                </div>
                <div class="panel-text" style="color: #fff3c4;" id="adminOutBox">{{ data.admin_output }}</div>
            </div>
        </div>

        <!-- Gauges -->
        <div class="sec-title">📊 Market Sentiment Gauges</div>
        <div class="grid-4">
            <div class="card-8k gauge-8k"><div class="gauge-lbl">WTI</div><div id="gWti"></div></div>
            <div class="card-8k gauge-8k"><div class="gauge-lbl">Brent</div><div id="gBrent"></div></div>
            <div class="card-8k gauge-8k"><div class="gauge-lbl">MOPs Mogas</div><div id="gMogas"></div></div>
            <div class="card-8k gauge-8k"><div class="gauge-lbl">MOPs Gasoline</div><div id="gGasoline"></div></div>
        </div>

        <div class="foot-8k">⚠️ အရောင်းအဝယ်မပြုလုပ်ပါ သတင်းအချက်အလက်တင်ပြခြင်းပါ</div>
    </div>

    <script>
        function buildGauge(sel, score) {
            return new ApexCharts(document.querySelector(sel), {
                series: [score],
                chart: { type: 'radialBar', height: 140, sparkline: { enabled: true } },
                plotOptions: {
                    radialBar: {
                        startAngle: -90, endAngle: 90,
                        track: { background: '#162038', strokeWidth: '78%' },
                        dataLabels: {
                            name: { show: false },
                            value: {
                                offsetY: -4, fontSize: '13px', fontWeight: 800, color: '#ffffff',
                                formatter: function(v) { return v >= 50 ? '▲ Bullish' : '▼ Bearish'; }
                            }
                        }
                    }
                },
                fill: { colors: [score >= 50 ? '#00f59b' : '#ff3366'] },
                theme: { mode: 'dark' }
            });
        }
        buildGauge("#gWti", {{ data.wti_gauge }}).render();
        buildGauge("#gBrent", {{ data.brent_gauge }}).render();
        buildGauge("#gMogas", {{ data.mogas_gauge }}).render();
        buildGauge("#gGasoline", {{ data.gasoline_gauge }}).render();

        function applyTrendStyle(valEl, signEl, isUp, labelText) {
            valEl.className = 'price-8k ' + (isUp ? 'price-up' : 'price-down');
            signEl.className = 'sign-pill ' + (isUp ? 'sign-up' : 'sign-down');
            signEl.innerText = (isUp ? '▲ ' : '▼ ') + labelText;
        }

        async function syncAll() {
            try {
                const res = await fetch('/api/market');
                const d = await res.json();
                document.getElementById('syncTime').innerText = d.last_update;

                document.getElementById('wtiVal').innerText = d.display_prices.WTI;
                applyTrendStyle(
                    document.getElementById('wtiVal'),
                    document.getElementById('wtiSign'),
                    d.trends.WTI === 'up',
                    d.trends.WTI === 'up' ? 'တက် (BUY)' : 'ကျ (SELL)'
                );

                document.getElementById('brentVal').innerText = d.display_prices.BRENT;
                applyTrendStyle(
                    document.getElementById('brentVal'),
                    document.getElementById('brentSign'),
                    d.trends.BRENT === 'up',
                    d.trends.BRENT === 'up' ? 'တက် (BUY)' : 'ကျ (SELL)'
                );

                document.getElementById('mogasVal').innerText = d.mops_display.MOGAS;
                applyTrendStyle(
                    document.getElementById('mogasVal'),
                    document.getElementById('mogasSign'),
                    d.mops_trends.MOGAS === 'up',
                    d.mops_trends.MOGAS === 'up' ? 'တက်' : 'ကျ'
                );

                document.getElementById('gasolineVal').innerText = d.mops_display.GASOLINE;
                applyTrendStyle(
                    document.getElementById('gasolineVal'),
                    document.getElementById('gasolineSign'),
                    d.mops_trends.GASOLINE === 'up',
                    d.mops_trends.GASOLINE === 'up' ? 'တက်' : 'ကျ'
                );

                document.getElementById('btcVal').innerText = d.crypto.BTC;
                applyTrendStyle(
                    document.getElementById('btcVal'),
                    document.getElementById('btcSign'),
                    d.crypto.BTC_TREND === 'up',
                    d.crypto.BTC_CHG
                );

                document.getElementById('ethVal').innerText = d.crypto.ETH;
                applyTrendStyle(
                    document.getElementById('ethVal'),
                    document.getElementById('ethSign'),
                    d.crypto.ETH_TREND === 'up',
                    d.crypto.ETH_CHG
                );

                document.getElementById('binanceMmBox').innerText = d.binance_ai_mm;
                document.getElementById('adminOutBox').innerText = d.admin_output;
            } catch (e) {}
        }
        setInterval(syncAll, 60000);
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
        f"● MOPs Mogas (${MOPS_MOGAS_PRICE:,.2f}) နှင့် MOPs Gasoline (${MOPS_GASOLINE_PRICE:,.2f}) ဈေးနှုန်းများကို ဆက်လက်စောင့်ကြည့်နေပါသည်။",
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
        "BTC_CHG": f"{btc['change_24h']:+.2f}%",
        "BTC_TREND": "up" if btc["change_24h"] >= 0 else "down",
        "ETH": f"${eth['price']:,.2f}",
        "ETH_CHG": f"{eth['change_24h']:+.2f}%",
        "ETH_TREND": "up" if eth["change_24h"] >= 0 else "down",
    }

    prompt = f"""
    You are a Binance-style Spot & Futures Market Intelligence Analyst focusing ONLY on BTC and ETH.
    Based on the live trading metrics and latest news below, write a clean, structured Burmese report.
    Do NOT use markdown symbols like ** or __ or * in your output. Use plain text and emojis only.

    BTC Data: {btc}
    ETH Data: {eth}
    Latest Headlines: {news}

    Format your response strictly with these sections in Burmese:
    1. TLDR (အနှစ်ချုပ်): (1 clear summary sentence in Burmese)
    2. Key Drivers (ဈေးကွက်တွန်းအားများ): (2-3 concise bullet points starting with '●' in Burmese)
    3. Risk Assessment (အန္တရာယ် သုံးသပ်ချက်):
       ● BTC: Support, Resistance, and bias (Bullish / Bearish / Neutral) in Burmese
       ● ETH: Support, Resistance, and bias (Bullish / Bearish / Neutral) in Burmese
    Keep it sharp, objective, and easy to read on Telegram. Do not give financial advice.
    """

    ai_summary = ask_gemini(prompt)
    if not ai_summary:
        btc_bias = "▲ Bullish (အတက်ဘက်)" if btc["sma_7_4h"] >= btc["sma_14_4h"] else "▼ Bearish (အကျဘက်)"
        eth_bias = "▲ Bullish (အတက်ဘက်)" if eth["sma_7_4h"] >= eth["sma_14_4h"] else "▼ Bearish (အကျဘက်)"
        ai_summary = (
            "📌 TLDR (အနှစ်ချုပ်):\n"
            f"● BTC (${btc['price']:,.2f}, {btc['change_24h']:+.2f}%) နှင့် ETH (${eth['price']:,.2f}, {eth['change_24h']:+.2f}%) ဈေးကွက်များ လှုပ်ရှားနေပါသည်။\n\n"
            "📈 Key Drivers (ဈေးကွက်တွန်းအားများ):\n"
            f"● BTC ဝယ်အား/ရောင်းအား: {btc['buy_pressure_pct']}% / {btc['sell_pressure_pct']}% (SMA7: ${btc['sma_7_4h']:,.2f} vs SMA14: ${btc['sma_14_4h']:,.2f})\n"
            f"● ETH ဝယ်အား/ရောင်းအား: {eth['buy_pressure_pct']}% / {eth['sell_pressure_pct']}% (SMA7: ${eth['sma_7_4h']:,.2f} vs SMA14: ${eth['sma_14_4h']:,.2f})\n"
            f"● သတင်းအနှစ်ချုပ်: {news[:150]}\n\n"
            "🛡️ Risk Assessment (အန္တရာယ် သုံးသပ်ချက်):\n"
            f"● BTC: Support ${btc['low_24h']:,.2f} | Resistance ${btc['high_24h']:,.2f} — {btc_bias}\n"
            f"● ETH: Support ${eth['low_24h']:,.2f} | Resistance ${eth['high_24h']:,.2f} — {eth_bias}"
        )
    ai_summary = ai_summary.replace("**", "").replace("__", "")
    current_market_cache["binance_ai_mm"] = ai_summary

    btc_arrow = "▲" if btc["change_24h"] >= 0 else "▼"
    eth_arrow = "▲" if eth["change_24h"] >= 0 else "▼"

    return (
        "💎 AUTO AI INTEL: BTC & ETH REPORT (မြန်မာဘာသာပြန်/သုံးသပ်ချက်) 💎\n\n"
        "💰 Live Update ဈေးနှုန်းများ (24H):\n"
        f"• BTC/USDT: ${btc['price']:,.2f} ({btc['change_24h']:+.2f}% {btc_arrow})\n"
        f"  └ High: ${btc['high_24h']:,.2f} | Low: ${btc['low_24h']:,.2f} | Vol: ${btc['volume_24h_usdt']}M\n"
        f"  └ ဝယ်အား/ရောင်းအား: 🟢 Buy {btc['buy_pressure_pct']}% vs 🔴 Sell {btc['sell_pressure_pct']}%\n\n"
        f"• ETH/USDT: ${eth['price']:,.2f} ({eth['change_24h']:+.2f}% {eth_arrow})\n"
        f"  └ High: ${eth['high_24h']:,.2f} | Low: ${eth['low_24h']:,.2f} | Vol: ${eth['volume_24h_usdt']}M\n"
        f"  └ ဝယ်အား/ရောင်းအား: 🟢 Buy {eth['buy_pressure_pct']}% vs 🔴 Sell {eth['sell_pressure_pct']}%\n\n"
        f"{ai_summary}\n\n"
        f"🕒 Sync: {time.strftime('%I:%M %p')} (Auto 4H Update)\n"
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

    mops_prices = {"MOGAS": MOPS_MOGAS_PRICE, "GASOLINE": MOPS_GASOLINE_PRICE}
    mops_display = {
        "MOGAS": f"${MOPS_MOGAS_PRICE:,.2f}",
        "GASOLINE": f"${MOPS_GASOLINE_PRICE:,.2f}"
    }
    mops_trends = {"MOGAS": MOPS_MOGAS_TREND, "GASOLINE": MOPS_GASOLINE_TREND}

    current_market_cache["prices"] = prices
    current_market_cache["display_prices"] = disp
    current_market_cache["trends"] = trends
    current_market_cache["mops_prices"] = mops_prices
    current_market_cache["mops_display"] = mops_display
    current_market_cache["mops_trends"] = mops_trends
    current_market_cache["admin_output"] = ADMIN_MESSAGE
    current_market_cache["last_update"] = time.strftime("%I:%M %p")
    current_market_cache["wti_gauge"] = 68 if trends["WTI"] == "up" else 38
    current_market_cache["brent_gauge"] = 70 if trends["BRENT"] == "up" else 40
    current_market_cache["mogas_gauge"] = 65 if mops_trends["MOGAS"] == "up" else 38
    current_market_cache["gasoline_gauge"] = 66 if mops_trends["GASOLINE"] == "up" else 38

@bot.message_handler(commands=['start'])
def handle_start(m):
    try:
        report = generate_btc_eth_ai_report()
        bot.send_message(m.chat.id, report)
    except Exception as e:
        bot.reply_to(m, f"⚠️ Error: {e}")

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
            if GROUP_CHAT_ID != 0:
                bot.send_message(GROUP_CHAT_ID, current_market_cache["ai_news"])
        except Exception as e:
            print(f"Telegram loop error: {e}", flush=True)
        time.sleep(14400)

def crypto_ai_loop():
    while True:
        try:
            if CRYPTO_PRIVATE_CHAT_ID != 0:
                report = generate_btc_eth_ai_report()
                bot.send_message(CRYPTO_PRIVATE_CHAT_ID, report)
                print("Auto 4H Crypto AI report sent.", flush=True)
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
