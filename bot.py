import time
import re
import requests
import threading
import os
import uuid
import imaplib
import smtplib
import email
from email.header import decode_header
from email.mime.text import MIMEText
import xml.etree.ElementTree as ET
from flask import Flask, render_template_string, jsonify
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
import google.generativeai as genai

app = Flask('')

# ======= [ CONFIGURATION - TOKENS & KEYS ] =======
TG_TOKEN = os.getenv("TG_TOKEN", "9247143136:AAFOnZ0KAUL0P4OKzjpdH1dc1ODx1P0xsyo")
GROUP_CHAT_ID = int(os.getenv("GROUP_CHAT_ID", "0"))
CRYPTO_PRIVATE_CHAT_ID = int(os.getenv("CRYPTO_PRIVATE_CHAT_ID", "1553473784"))
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "AQ.Ab8RN6K5cRbvxjQPe6adgTp70A0BXd8KanVSF7dHqnnueOJXifQ")

# ======= [ FACEBOOK PAGE AUTO POST CONFIG ] =======
FB_PAGE_ID = os.getenv("FB_PAGE_ID", "61596981080298")
FB_PAGE_ACCESS_TOKEN = os.getenv("FB_PAGE_ACCESS_TOKEN", "YOUR_PAGE_ACCESS_TOKEN_HERE")

# ======= [ GMAIL AUTO-READ & APPROVAL CONFIG ] =======
MAIL_USER = os.getenv("MAIL_USER", "gravadattha@gmail.com")
MAIL_APP_PASSWORD = os.getenv("MAIL_APP_PASSWORD", "")
MAIL_CHECK_INTERVAL = int(os.getenv("MAIL_CHECK_INTERVAL", "120"))
MAIL_ADMIN_CHAT_ID = int(os.getenv("MAIL_ADMIN_CHAT_ID", str(CRYPTO_PRIVATE_CHAT_ID)))

genai.configure(api_key=GOOGLE_API_KEY)
GEMINI_MODEL = "gemini-2.5-flash"

# =========================================================
# [ ADMIN INPUT ] - Default Admin Message
# =========================================================
ADMIN_MESSAGE = """● QR စနစ်ဖြင့်တစ်နိုင်ငံလုံး ဆိုင်ပေါင်း ၁၉၂၇ ဆိုင်တပ်ဆင်ရောင်းချ ပေးနေပါသည်
● မန်ဘာများအားလုံး မိမိတို့ ပိုင်ဆိုင်မှုကို သေချာ စီမံခန့်ခွဲကြပါရန်။"""

# =========================================================
# [ DEFAULT MOPS INPUT ] - Updated dynamically via Telegram "Mogas" & "Gasoline"
# =========================================================
MOPS_MOGAS_PRICE = 95.70
MOPS_GASOLINE_PRICE = 128.26
MOPS_MOGAS_TREND = "up"
MOPS_GASOLINE_TREND = "up"
# =========================================================

cache_lock = threading.Lock()
mail_lock = threading.Lock()
PENDING_EMAILS = {}
PROCESSED_MSG_IDS = set()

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
    "wti_gauge": 68,
    "brent_gauge": 70,
    "mogas_gauge": 65,
    "gasoline_gauge": 66,
    "headlines": [],
    "ai_news": "● Global energy market headlines are being collected...",
    "binance_report": "● Binance AI Report data is being updated...",
    "last_mops_text": "MOPs Mogas & MOPs Gasoline Live Tracking Active.",
    "admin_output": ADMIN_MESSAGE
}

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>FINANCIAL MARKET LIVE</title>
    <script src="https://cdn.jsdelivr.net/npm/apexcharts"></script>
    <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;600;700;800&display=swap" rel="stylesheet">
    <style>
        :root {
            --bg-8k: #03050a;
            --card-8k: rgba(12, 19, 36, 0.94);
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
        html, body {
            max-width: 100%;
            overflow-x: hidden;
            background:
                radial-gradient(circle at 12% 10%, rgba(0, 229, 255, 0.14), transparent 34%),
                radial-gradient(circle at 88% 12%, rgba(181, 123, 255, 0.14), transparent 34%),
                radial-gradient(circle at 50% 90%, rgba(0, 245, 155, 0.08), transparent 40%),
                var(--bg-8k);
            color: var(--text-8k);
            min-height: 100vh;
            padding: 16px 12px 36px;
        }
        .wrap { max-width: 1200px; margin: 0 auto; width: 100%; }
        .banner-8k {
            background: linear-gradient(145deg, rgba(13, 22, 43, 0.96), rgba(7, 11, 22, 0.98));
            border: 1px solid rgba(0, 229, 255, 0.35);
            border-radius: 20px;
            padding: 22px 16px;
            text-align: center;
            box-shadow: 0 20px 50px rgba(0, 0, 0, 0.65);
            margin-bottom: 18px;
        }
        .live-tag {
            display: inline-flex; align-items: center; gap: 8px;
            padding: 5px 14px; border-radius: 999px;
            background: var(--emerald-bg); border: 1px solid rgba(0, 245, 155, 0.45);
            color: var(--emerald-8k); font-size: 0.72rem; font-weight: 800; letter-spacing: 0.8px;
            margin-bottom: 8px;
        }
        .live-dot {
            width: 8px; height: 8px; border-radius: 50%;
            background: var(--emerald-8k); box-shadow: 0 0 12px var(--emerald-8k);
            animation: blink8k 1.4s infinite;
        }
        @keyframes blink8k { 0%, 100% { opacity: 1; } 50% { opacity: 0.3; } }
        .main-title {
            font-size: 1.85rem; font-weight: 800; letter-spacing: 1px;
            background: linear-gradient(90deg, #ffffff 0%, #00e5ff 50%, #ffd166 100%);
            -webkit-background-clip: text; -webkit-text-fill-color: transparent;
        }
        .sub-greet { display: block; margin-top: 6px; color: var(--gold-8k); font-weight: 700; font-size: 0.94rem; }
        .meta-bar {
            margin-top: 10px; display: flex; flex-wrap: wrap; justify-content: center; align-items: center; gap: 10px;
            font-size: 0.78rem; color: var(--muted-8k);
        }
        .btn-sync {
            background: rgba(0, 229, 255, 0.14); color: var(--cyan-8k);
            border: 1px solid rgba(0, 229, 255, 0.45); border-radius: 8px;
            padding: 4px 12px; font-weight: 800; font-size: 0.76rem; cursor: pointer;
        }
        .sec-title {
            margin: 18px 0 10px;
            font-size: 0.84rem; font-weight: 800; letter-spacing: 0.7px; text-transform: uppercase;
            color: var(--cyan-8k);
        }
        .grid-6 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
        .grid-4 { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; }
        .grid-2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
        .card-8k {
            background: var(--card-8k);
            border: 1px solid var(--border-8k);
            border-radius: 16px;
            padding: 16px;
            min-width: 0;
            box-shadow: 0 12px 28px rgba(0, 0, 0, 0.42);
        }
        .asset-wti { border-top: 3px solid #00e5ff; }
        .asset-brent { border-top: 3px solid #38bdf8; }
        .asset-mogas { border-top: 3px solid #ffd166; }
        .asset-gasoline { border-top: 3px solid #ff9f1c; }
        .asset-btc { border-top: 3px solid #f7931a; }
        .asset-eth { border-top: 3px solid #b57bff; }
        .asset-top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; gap: 6px; }
        .asset-name { font-size: 0.86rem; font-weight: 800; color: var(--muted-8k); }
        .asset-tag { font-size: 0.66rem; font-weight: 800; padding: 2px 7px; border-radius: 6px; background: rgba(255,255,255,0.06); color: #cbd5e1; white-space: nowrap; }
        .price-8k { font-size: 1.5rem; font-weight: 800; margin-bottom: 10px; }
        .price-up { color: var(--emerald-8k); }
        .price-down { color: var(--crimson-8k); }
        .sign-pill {
            display: inline-flex; align-items: center; gap: 5px;
            padding: 4px 11px; border-radius: 999px;
            font-size: 0.72rem; font-weight: 800;
        }
        .sign-up { background: var(--emerald-bg); color: var(--emerald-8k); border: 1px solid rgba(0, 245, 155, 0.45); }
        .sign-down { background: var(--crimson-bg); color: var(--crimson-8k); border: 1px solid rgba(255, 51, 102, 0.45); }
        .panel-head {
            font-size: 0.88rem; font-weight: 800; margin-bottom: 10px;
            padding-bottom: 8px; border-bottom: 1px solid rgba(148, 163, 184, 0.16);
            display: flex; align-items: center; justify-content: space-between; gap: 8px;
        }
        .panel-text {
            font-size: 0.88rem; line-height: 1.75; color: #f1f5f9;
            white-space: pre-line; word-break: break-word;
        }
        .admin-box-8k {
            border: 1px solid rgba(255, 209, 102, 0.42);
            background: linear-gradient(160deg, rgba(36, 28, 10, 0.5), rgba(12, 19, 36, 0.94));
        }
        .binance-box-8k {
            border: 1px solid rgba(181, 123, 255, 0.42);
            background: linear-gradient(160deg, rgba(25, 15, 45, 0.52), rgba(12, 19, 36, 0.94));
        }
        .gauge-8k { text-align: center; padding: 10px 8px; }
        .gauge-lbl { font-size: 0.74rem; font-weight: 800; color: var(--muted-8k); margin-bottom: 2px; }
        .gauge-chart-wrap { width: 100%; max-width: 145px; margin: 0 auto; overflow: hidden; }
        .foot-8k {
            margin-top: 20px; text-align: center; padding: 12px;
            border-radius: 12px; background: var(--crimson-bg);
            border: 1px solid rgba(255, 51, 102, 0.35); color: #ff9eb5;
            font-size: 0.8rem; font-weight: 800;
        }
        @media (max-width: 900px) {
            .grid-6 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
            .grid-4 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
            .grid-2 { grid-template-columns: minmax(0, 1fr); }
        }
        @media (max-width: 540px) {
            .main-title { font-size: 1.35rem; }
            .grid-6 { grid-template-columns: minmax(0, 1fr); }
            .grid-4 { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
            .price-8k { font-size: 1.38rem; }
        }
    </style>
</head>
<body>
    <div class="wrap">
        <div class="banner-8k">
            <div class="live-tag"><span class="live-dot"></span> LIVE</div>
            <h1 class="main-title">FINANCIAL MARKET LIVE</h1>
            <span class="sub-greet">(မင်္ဂလာရှိသောနေ့လေးဖြစ်ပါစေ)</span>
            <div class="meta-bar">
                <span>Last Sync: <strong id="syncTime">{{ data.last_update }}</strong></span>
                <button class="btn-sync" onclick="syncAll()">↻ Refresh</button>
            </div>
        </div>

        <div class="sec-title">WTI • Brent • MOPs Mogas • MOPs Gasoline • BTC • ETH</div>
        <div class="grid-6">
            <div class="card-8k asset-wti">
                <div class="asset-top">
                    <span class="asset-name">WTI</span>
                    <span class="asset-tag">CRUDE</span>
                </div>
                <div class="price-8k {{ 'price-up' if data.trends.WTI == 'up' else 'price-down' }}" id="wtiVal">{{ data.display_prices.WTI }}</div>
                <span class="sign-pill {{ 'sign-up' if data.trends.WTI == 'up' else 'sign-down' }}" id="wtiSign">
                    {{ '▲ BUY' if data.trends.WTI == 'up' else '▼ SELL' }}
                </span>
            </div>

            <div class="card-8k asset-brent">
                <div class="asset-top">
                    <span class="asset-name">Brent</span>
                    <span class="asset-tag">CRUDE</span>
                </div>
                <div class="price-8k {{ 'price-up' if data.trends.BRENT == 'up' else 'price-down' }}" id="brentVal">{{ data.display_prices.BRENT }}</div>
                <span class="sign-pill {{ 'sign-up' if data.trends.BRENT == 'up' else 'sign-down' }}" id="brentSign">
                    {{ '▲ BUY' if data.trends.BRENT == 'up' else '▼ SELL' }}
                </span>
            </div>

            <div class="card-8k asset-mogas">
                <div class="asset-top">
                    <span class="asset-name">MOPs Mogas</span>
                    <span class="asset-tag">RON 92</span>
                </div>
                <div class="price-8k {{ 'price-up' if data.mops_trends.MOGAS == 'up' else 'price-down' }}" id="mogasVal">{{ data.mops_display.MOGAS }}</div>
                <span class="sign-pill {{ 'sign-up' if data.mops_trends.MOGAS == 'up' else 'sign-down' }}" id="mogasSign">
                    {{ '▲ BUY' if data.mops_trends.MOGAS == 'up' else '▼ SELL' }}
                </span>
            </div>

            <div class="card-8k asset-gasoline">
                <div class="asset-top">
                    <span class="asset-name">MOPs Gasoline</span>
                    <span class="asset-tag">10PPM</span>
                </div>
                <div class="price-8k {{ 'price-up' if data.mops_trends.GASOLINE == 'up' else 'price-down' }}" id="gasolineVal">{{ data.mops_display.GASOLINE }}</div>
                <span class="sign-pill {{ 'sign-up' if data.mops_trends.GASOLINE == 'up' else 'sign-down' }}" id="gasolineSign">
                    {{ '▲ BUY' if data.mops_trends.GASOLINE == 'up' else '▼ SELL' }}
                </span>
            </div>

            <div class="card-8k asset-btc">
                <div class="asset-top">
                    <span class="asset-name">BTC</span>
                    <span class="asset-tag">USDT</span>
                </div>
                <div class="price-8k {{ 'price-up' if data.crypto.BTC_TREND == 'up' else 'price-down' }}" id="btcVal">{{ data.crypto.BTC }}</div>
                <span class="sign-pill {{ 'sign-up' if data.crypto.BTC_TREND == 'up' else 'sign-down' }}" id="btcSign">
                    {{ '▲ ' if data.crypto.BTC_TREND == 'up' else '▼ ' }}{{ data.crypto.BTC_CHG }}
                </span>
            </div>

            <div class="card-8k asset-eth">
                <div class="asset-top">
                    <span class="asset-name">ETH</span>
                    <span class="asset-tag">USDT</span>
                </div>
                <div class="price-8k {{ 'price-up' if data.crypto.ETH_TREND == 'up' else 'price-down' }}" id="ethVal">{{ data.crypto.ETH }}</div>
                <span class="sign-pill {{ 'sign-up' if data.crypto.ETH_TREND == 'up' else 'sign-down' }}" id="ethSign">
                    {{ '▲ ' if data.crypto.ETH_TREND == 'up' else '▼ ' }}{{ data.crypto.ETH_CHG }}
                </span>
            </div>
        </div>

        <div class="sec-title">BINANCE REPORT & ADMIN OUTPUT</div>
        <div class="grid-2">
            <div class="card-8k binance-box-8k">
                <div class="panel-head" style="color: var(--violet-8k);">
                    <span>BINANCE REPORT</span>
                    <span class="asset-tag">LIVE AI</span>
                </div>
                <div class="panel-text" id="binanceBox">{{ data.binance_report }}</div>
            </div>

            <div class="card-8k admin-box-8k">
                <div class="panel-head" style="color: var(--gold-8k);">
                    <span>ADMIN OUTPUT</span>
                    <span class="asset-tag">OFFICIAL</span>
                </div>
                <div class="panel-text" style="color: #fff3c4;" id="adminOutBox">{{ data.admin_output }}</div>
            </div>
        </div>

        <div class="sec-title">SENTIMENT</div>
        <div class="grid-4">
            <div class="card-8k gauge-8k"><div class="gauge-lbl">WTI</div><div class="gauge-chart-wrap"><div id="gWti"></div></div></div>
            <div class="card-8k gauge-8k"><div class="gauge-lbl">Brent</div><div class="gauge-chart-wrap"><div id="gBrent"></div></div></div>
            <div class="card-8k gauge-8k"><div class="gauge-lbl">MOPs Mogas</div><div class="gauge-chart-wrap"><div id="gMogas"></div></div></div>
            <div class="card-8k gauge-8k"><div class="gauge-lbl">MOPs Gasoline</div><div class="gauge-chart-wrap"><div id="gGasoline"></div></div></div>
        </div>

        <div class="foot-8k">⚠️ အရောင်းအဝယ်မပြုလုပ်ပါ သတင်းအချက်အလက်တင်ပြခြင်းပါ</div>
    </div>

    <script>
        function buildGauge(sel, score) {
            return new ApexCharts(document.querySelector(sel), {
                series: [score],
                chart: { type: 'radialBar', width: 140, height: 100, sparkline: { enabled: true } },
                plotOptions: {
                    radialBar: {
                        startAngle: -90, endAngle: 90,
                        track: { background: '#162038', strokeWidth: '78%' },
                        dataLabels: {
                            name: { show: false },
                            value: {
                                offsetY: -2, fontSize: '11px', fontWeight: 800, color: '#ffffff',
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
                const res = await fetch('/api/market?refresh=1');
                const d = await res.json();
                document.getElementById('syncTime').innerText = d.last_update;

                document.getElementById('wtiVal').innerText = d.display_prices.WTI;
                applyTrendStyle(
                    document.getElementById('wtiVal'),
                    document.getElementById('wtiSign'),
                    d.trends.WTI === 'up',
                    d.trends.WTI === 'up' ? 'BUY' : 'SELL'
                );

                document.getElementById('brentVal').innerText = d.display_prices.BRENT;
                applyTrendStyle(
                    document.getElementById('brentVal'),
                    document.getElementById('brentSign'),
                    d.trends.BRENT === 'up',
                    d.trends.BRENT === 'up' ? 'BUY' : 'SELL'
                );

                document.getElementById('mogasVal').innerText = d.mops_display.MOGAS;
                applyTrendStyle(
                    document.getElementById('mogasVal'),
                    document.getElementById('mogasSign'),
                    d.mops_trends.MOGAS === 'up',
                    d.mops_trends.MOGAS === 'up' ? 'BUY' : 'SELL'
                );

                document.getElementById('gasolineVal').innerText = d.mops_display.GASOLINE;
                applyTrendStyle(
                    document.getElementById('gasolineVal'),
                    document.getElementById('gasolineSign'),
                    d.mops_trends.GASOLINE === 'up',
                    d.mops_trends.GASOLINE === 'up' ? 'BUY' : 'SELL'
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

                document.getElementById('binanceBox').innerText = d.binance_report;
                document.getElementById('adminOutBox').innerText = d.admin_output;
            } catch (e) {}
        }
        setInterval(syncAll, 60000);
    </script>
</body>
</html>"""

bot = telebot.TeleBot(TG_TOKEN)

# ======= [ GMAIL HELPERS ] =======
def decode_mime_header(value):
    if not value:
        return ""
    parts = decode_header(value)
    decoded = []
    for text, charset in parts:
        if isinstance(text, bytes):
            decoded.append(text.decode(charset or "utf-8", errors="replace"))
        else:
            decoded.append(str(text))
    return "".join(decoded).strip()

def get_email_body(msg):
    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            cdisp = str(part.get("Content-Disposition") or "")
            if ctype == "text/plain" and "attachment" not in cdisp:
                payload = part.get_payload(decode=True)
                if payload:
                    return payload.decode(part.get_content_charset() or "utf-8", errors="replace").strip()
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            return payload.decode(msg.get_content_charset() or "utf-8", errors="replace").strip()
    return ""

def is_ignorable_email(sender: str, subject: str) -> bool:
    s_low = (sender or "").lower()
    sub_low = (subject or "").lower()
    skip_keywords = [
        "no-reply", "noreply", "mailer-daemon", "postmaster",
        "newsletter", "notification", "updates@", "alerts@"
    ]
    if MAIL_USER.lower() in s_low:
        return True
    if any(k in s_low for k in skip_keywords):
        return True
    if "unsubscribe" in sub_low:
        return True
    return False

def generate_email_draft(sender: str, subject: str, body: str) -> str:
    short_body = body[:1500]
    if GOOGLE_API_KEY and GOOGLE_API_KEY.startswith("AIza"):
        try:
            model = genai.GenerativeModel(GEMINI_MODEL)
            prompt = (
                f"You are an assistant drafting a polite, concise email reply for {MAIL_USER}.\n"
                "Rules:\n"
                "1. If the email does NOT need a reply (e.g. receipt, OTP, promo, automated notice), output exactly: NO_REPLY\n"
                "2. Otherwise, write ONLY the reply email body in the same language as the sender (Burmese or English). "
                "Do not invent facts or prices.\n\n"
                f"From: {sender}\nSubject: {subject}\nBody:\n{short_body}"
            )
            res = model.generate_content(prompt)
            if res and res.text:
                return res.text.strip()
        except Exception as e:
            print(f"Email AI draft error: {e}", flush=True)
    return "Thank you for your email. I have received your message and will get back to you shortly."

def send_smtp_reply(item: dict, final_body: str):
    mime = MIMEText(final_body, "plain", "utf-8")
    mime["From"] = MAIL_USER
    mime["To"] = item["from_addr"]
    subj = item["subject"] or "Your email"
    mime["Subject"] = subj if subj.lower().startswith("re:") else f"Re: {subj}"
    if item.get("message_id"):
        mime["In-Reply-To"] = item["message_id"]
        mime["References"] = item["message_id"]

    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15) as smtp:
        smtp.login(MAIL_USER, MAIL_APP_PASSWORD)
        smtp.send_message(mime)

def notify_telegram_mail_draft(item: dict):
    if not MAIL_ADMIN_CHAT_ID:
        return
    markup = InlineKeyboardMarkup()
    markup.row(
        InlineKeyboardButton("✅ Approve & Send", callback_data=f"mail_send:{item['id']}"),
        InlineKeyboardButton("❌ Skip", callback_data=f"mail_skip:{item['id']}")
    )
    text = (
        "📧 Email အသစ်ဝင်လာပါတယ် (Reply Draft အဆင်သင့်)\n\n"
        f"ID: {item['id']}\n"
        f"From: {item['from_addr']}\n"
        f"Subject: {item['subject']}\n\n"
        f"📩 Message:\n{item['body'][:400]}\n\n"
        f"✍️ Proposed Reply:\n{item['draft']}\n\n"
        f"ပြင်ပြီးပို့ချင်ရင်: /editmail {item['id']} စာသားအသစ်"
    )
    bot.send_message(MAIL_ADMIN_CHAT_ID, text, reply_markup=markup)

def check_unread_emails_once():
    if not MAIL_APP_PASSWORD:
        return
    try:
        mail = imaplib.IMAP4_SSL("imap.gmail.com", 993)
        mail.login(MAIL_USER, MAIL_APP_PASSWORD)
        mail.select("INBOX")
        status, data = mail.search(None, "UNSEEN")
        if status != "OK" or not data or not data[0]:
            mail.logout()
            return

        for num in data[0].split()[-5:]:
            res, msg_data = mail.fetch(num, "(RFC822)")
            if res != "OK" or not msg_data or not msg_data[0]:
                continue
            raw_email = msg_data[0][1]
            msg = email.message_from_bytes(raw_email)

            msg_id = (msg.get("Message-ID") or "").strip()
            with mail_lock:
                if msg_id and msg_id in PROCESSED_MSG_IDS:
                    continue

            sender = decode_mime_header(msg.get("Reply-To") or msg.get("From"))
            subject = decode_mime_header(msg.get("Subject"))
            body = get_email_body(msg)

            with mail_lock:
                if msg_id:
                    PROCESSED_MSG_IDS.add(msg_id)

            if is_ignorable_email(sender, subject):
                continue

            draft = generate_email_draft(sender, subject, body)
            if draft.upper() == "NO_REPLY":
                continue

            pid = str(uuid.uuid4())[:6]
            item = {
                "id": pid,
                "from_addr": sender,
                "subject": subject,
                "body": body,
                "message_id": msg_id,
                "draft": draft,
                "status": "pending",
            }
            with mail_lock:
                PENDING_EMAILS[pid] = item

            notify_telegram_mail_draft(item)
        mail.logout()
    except Exception as e:
        print(f"Email check error: {e}", flush=True)

def mail_watcher_loop():
    while True:
        check_unread_emails_once()
        time.sleep(MAIL_CHECK_INTERVAL)

# ======= [ TRANSLATION & MARKET HELPERS ] =======
def free_translate_chunk_to_my(text: str) -> str:
    clean = text.strip()
    if not clean:
        return ""
    try:
        res = requests.get(
            "https://translate.googleapis.com/translate_a/single",
            params={"client": "gtx", "sl": "auto", "tl": "my", "dt": "t", "q": clean},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=6,
        )
        if res.status_code == 200:
            data = res.json()
            if data and isinstance(data, list) and data[0]:
                return "".join(part[0] for part in data[0] if part and part[0]).strip()
    except Exception as e:
        print(f"Free translate error: {e}", flush=True)
    return clean

def translate_text_to_my(text: str) -> str:
    clean_input = text.strip()
    if not clean_input:
        return ""

    if GOOGLE_API_KEY and GOOGLE_API_KEY.startswith("AIza"):
        try:
            model = genai.GenerativeModel(GEMINI_MODEL)
            prompt = (
                "Translate the following text into clear, natural Burmese. "
                "Keep numbers, prices, and percentages accurate. Do not use ** or __ or * symbols.\n\n"
                f"{clean_input}"
            )
            response = model.generate_content(prompt)
            if response and response.text and len(response.text.strip()) > 3:
                return response.text.replace("**", "").replace("__", "").strip()
        except Exception as e:
            print(f"Gemini generate error: {e}", flush=True)

    lines = [ln.strip() for ln in clean_input.splitlines() if ln.strip()]
    filtered = []
    for ln in lines:
        low = ln.lower()
        if "install binance app" in low or low.startswith("http://") or low.startswith("https://"):
            continue
        item = ln.lstrip("-•*0123456789. ").strip()
        if item:
            filtered.append(item)

    if not filtered:
        return clean_input

    translated_lines = []
    batch = []
    batch_len = 0

    def flush_batch():
        nonlocal batch, batch_len
        if not batch:
            return
        joined = "\n".join(batch)
        tr = free_translate_chunk_to_my(joined)
        for tr_line in tr.splitlines():
            t = tr_line.strip().lstrip("●•-* ").strip()
            if t:
                translated_lines.append(f"● {t}")
        batch = []
        batch_len = 0

    for item in filtered:
        if batch_len + len(item) > 700:
            flush_batch()
        batch.append(item)
        batch_len += len(item) + 1
    flush_batch()

    return "\n".join(translated_lines) if translated_lines else clean_input

def translate_for_admin_output(raw_text: str) -> str:
    clean_input = raw_text.strip()
    if not clean_input:
        with cache_lock:
            return current_market_cache["admin_output"]
    translated = translate_text_to_my(clean_input)
    return translated if translated else clean_input

def parse_and_update_mops_from_text(text: str) -> list:
    updated = []
    mogas_match = re.search(r'(?:mops\s*)?mogas[^0-9\n]*([0-9]+(?:\.[0-9]+)?)', text, re.IGNORECASE)
    gasoline_match = re.search(r'(?:mops\s*)?gasoline[^0-9\n]*([0-9]+(?:\.[0-9]+)?)', text, re.IGNORECASE)

    with cache_lock:
        if mogas_match:
            val = float(mogas_match.group(1))
            prev = current_market_cache["mops_prices"]["MOGAS"]
            trend = "up" if val >= prev else "down"
            current_market_cache["mops_prices"]["MOGAS"] = val
            current_market_cache["mops_display"]["MOGAS"] = f"${val:,.2f}"
            current_market_cache["mops_trends"]["MOGAS"] = trend
            current_market_cache["mogas_gauge"] = 68 if trend == "up" else 36
            updated.append(f"MOPs Mogas: ${val:,.2f} ({'▲ BUY' if trend == 'up' else '▼ SELL'})")

        if gasoline_match:
            val = float(gasoline_match.group(1))
            prev = current_market_cache["mops_prices"]["GASOLINE"]
            trend = "up" if val >= prev else "down"
            current_market_cache["mops_prices"]["GASOLINE"] = val
            current_market_cache["mops_display"]["GASOLINE"] = f"${val:,.2f}"
            current_market_cache["mops_trends"]["GASOLINE"] = trend
            current_market_cache["gasoline_gauge"] = 68 if trend == "up" else 36
            updated.append(f"MOPs Gasoline: ${val:,.2f} ({'▲ BUY' if trend == 'up' else '▼ SELL'})")

        if updated:
            current_market_cache["last_mops_text"] = text.strip()
            current_market_cache["last_update"] = time.strftime("%I:%M %p")

    return updated

def fetch_oil_headlines() -> list:
    headlines = []
    feeds = [
        "https://www.cnbc.com/id/19832390/device/rss/rss.html",
        "https://feeds.finance.yahoo.com/rss/2.0/headline?s=CL=F,BZ=F&region=US&lang=en-US",
        "https://www.investing.com/rss/news_301.rss"
    ]
    for url in feeds:
        try:
            res = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=5)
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
    with cache_lock:
        current_market_cache["headlines"] = headlines
        mogas_p = current_market_cache["mops_prices"]["MOGAS"]
        gasoline_p = current_market_cache["mops_prices"]["GASOLINE"]

    wti_val = prices["WTI"]
    brent_val = prices["BRENT"]
    spread = round(brent_val - wti_val, 2)
    lines = [
        f"● WTI: ${wti_val:,.2f} | Brent: ${brent_val:,.2f} | Spread: ${spread:,.2f}",
        f"● MOPs Mogas: ${mogas_p:,.2f} | MOPs Gasoline: ${gasoline_p:,.2f}",
    ]
    if headlines:
        tr_news = free_translate_chunk_to_my(headlines[0])
        lines.append(f"● {tr_news}")
    else:
        lines.append("● ရေနံနှင့် စွမ်းအင်ဈေးကွက် သတင်းများကို ဆက်လက် စောင့်ကြည့်နေပါသည်။")
    return "\n".join(lines)

def fetch_binance_symbol_intel(symbol: str) -> dict:
    base_url = "https://data-api.binance.vision/api/v3"
    t_res = requests.get(f"{base_url}/ticker/24hr", params={"symbol": symbol}, timeout=6).json()
    k_res = requests.get(f"{base_url}/klines", params={"symbol": symbol, "interval": "4h", "limit": 14}, timeout=6).json()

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
        "https://cointelegraph.com/rss/tag/ethereum",
        "https://www.coindesk.com/arc/outboundfeeds/rss/"
    ]
    for feed_url in feeds:
        try:
            res = requests.get(feed_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=5)
            root = ET.fromstring(res.content)
            for item in root.findall('.//item')[:3]:
                title_el = item.find('title')
                if title_el is not None and title_el.text:
                    t = title_el.text.strip()
                    if t and t not in headlines:
                        headlines.append(t)
        except Exception:
            continue
    return " | ".join(headlines[:6]) if headlines else "No major breaking headlines in the last few hours."

def build_dynamic_burmese_fallback(btc: dict, eth: dict, news: str) -> str:
    btc_trend_mm = "4H SMA7 က SMA14 အထက်မှာ ရှိနေပြီး ဝယ်အားဘက် ပိုသာနေပါတယ်" if btc["sma_7_4h"] >= btc["sma_14_4h"] else "4H SMA7 က SMA14 အောက်မှာ ရှိနေပြီး ရောင်းအားဖိအား ရှိနေပါတယ်"
    eth_trend_mm = "4H SMA7 က SMA14 အထက်မှာ ရှိနေပြီး ဝယ်အားဘက် ပိုသာနေပါတယ်" if eth["sma_7_4h"] >= eth["sma_14_4h"] else "4H SMA7 က SMA14 အောက်မှာ ရှိနေပြီး ရောင်းအားဖိအား ရှိနေပါတယ်"
    btc_bias = "▲ Bullish" if btc["sma_7_4h"] >= btc["sma_14_4h"] else "▼ Bearish"
    eth_bias = "▲ Bullish" if eth["sma_7_4h"] >= eth["sma_14_4h"] else "▼ Bearish"
    news_my = free_translate_chunk_to_my(news[:160])

    return (
        "📌 Live ဈေးကွက်သုံးသပ်ချက် (မြန်မာဘာသာ):\n"
        f"● BTC (${btc['price']:,.2f}, 24H {btc['change_24h']:+.2f}%): {btc_trend_mm} (Buy {btc['buy_pressure_pct']}% / Sell {btc['sell_pressure_pct']}%)။\n"
        f"● ETH (${eth['price']:,.2f}, 24H {eth['change_24h']:+.2f}%): {eth_trend_mm} (Buy {eth['buy_pressure_pct']}% / Sell {eth['sell_pressure_pct']}%)။\n"
        "● Macro (Fed & US CPI): Fed အတိုးနှုန်း 4.00%–4.25% သို့ တိုးထားမှုနှင့် US CPI 3.7% YoY / Core 2.9% YoY ဖောင်းပွမှု အခြေအနေများကြောင့် Crypto ဈေးကွက် အတက်အကျကို စောင့်ကြည့်ရပါမည်။\n"
        f"● နောက်ဆုံးသတင်းအကျဉ်း: {news_my}\n\n"
        "🛡️ Support / Resistance:\n"
        f"● BTC: Support ${btc['low_24h']:,.2f} | Resistance ${btc['high_24h']:,.2f} ({btc_bias})\n"
        f"● ETH: Support ${eth['low_24h']:,.2f} | Resistance ${eth['high_24h']:,.2f} ({eth_bias})"
    )

def generate_btc_eth_ai_report() -> str:
    btc = fetch_binance_symbol_intel("BTCUSDT")
    eth = fetch_binance_symbol_intel("ETHUSDT")
    news = fetch_binance_crypto_headlines()

    with cache_lock:
        current_market_cache["crypto"] = {
            "BTC": f"${btc['price']:,.2f}",
            "BTC_CHG": f"{btc['change_24h']:+.2f}%",
            "BTC_TREND": "up" if btc["change_24h"] >= 0 else "down",
            "ETH": f"${eth['price']:,.2f}",
            "ETH_CHG": f"{eth['change_24h']:+.2f}%",
            "ETH_TREND": "up" if eth["change_24h"] >= 0 else "down",
        }

    ai_summary = build_dynamic_burmese_fallback(btc, eth, news)

    with cache_lock:
        current_market_cache["binance_report"] = ai_summary
        current_market_cache["last_update"] = time.strftime("%I:%M %p")

    btc_arrow = "▲" if btc["change_24h"] >= 0 else "▼"
    eth_arrow = "▲" if eth["change_24h"] >= 0 else "▼"

    return (
        "💎 BINANCE REPORT: BTC & ETH 💎\n\n"
        "💰 Live 24H:\n"
        f"• BTC/USDT: ${btc['price']:,.2f} ({btc['change_24h']:+.2f}% {btc_arrow})\n"
        f"  └ High: ${btc['high_24h']:,.2f} | Low: ${btc['low_24h']:,.2f} | Vol: ${btc['volume_24h_usdt']}M\n"
        f"  └ Buy {btc['buy_pressure_pct']}% vs Sell {btc['sell_pressure_pct']}%\n\n"
        f"• ETH/USDT: ${eth['price']:,.2f} ({eth['change_24h']:+.2f}% {eth_arrow})\n"
        f"  └ High: ${eth['high_24h']:,.2f} | Low: ${eth['low_24h']:,.2f} | Vol: ${eth['volume_24h_usdt']}M\n"
        f"  └ Buy {eth['buy_pressure_pct']}% vs Sell {eth['sell_pressure_pct']}%\n\n"
        f"{ai_summary}\n\n"
        f"🕒 Sync: {time.strftime('%I:%M %p')}\n"
        "⚠️ အရောင်းအဝယ်မပြုလုပ်ပါ သတင်းအချက်အလက်တင်ပြခြင်းပါ"
    )

def fetch_yahoo_oil_price(symbol):
    try:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=1m&range=1d"
        headers = {'User-Agent': 'Mozilla/5.0'}
        response = requests.get(url, headers=headers, timeout=5).json()
        meta = response['chart']['result'][0]['meta']
        price = meta['regularMarketPrice']
        prev_close = meta['previousClose']
        trend = "up" if price >= prev_close else "down"
        return round(float(price), 2), trend
    except Exception as e:
        print(f"Yahoo Finance error for {symbol}: {e}", flush=True)
        return None, None

def update_dashboard_data(refresh_crypto: bool = False):
    with cache_lock:
        prices = current_market_cache["prices"].copy()
        disp = current_market_cache["display_prices"].copy()
        trends = current_market_cache["trends"].copy()
        mops_trends = current_market_cache["mops_trends"].copy()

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

    with cache_lock:
        current_market_cache["prices"] = prices
        current_market_cache["display_prices"] = disp
        current_market_cache["trends"] = trends
        current_market_cache["last_update"] = time.strftime("%I:%M %p")
        current_market_cache["wti_gauge"] = 68 if trends["WTI"] == "up" else 38
        current_market_cache["brent_gauge"] = 70 if trends["BRENT"] == "up" else 40
        current_market_cache["mogas_gauge"] = 65 if mops_trends["MOGAS"] == "up" else 38
        current_market_cache["gasoline_gauge"] = 66 if mops_trends["GASOLINE"] == "up" else 38

    if refresh_crypto:
        try:
            generate_btc_eth_ai_report()
        except Exception as e:
            print(f"On-demand crypto refresh error: {e}", flush=True)

@app.route('/')
def home():
    update_dashboard_data(refresh_crypto=True)
    with cache_lock:
        snapshot = {
            "prices": current_market_cache["prices"].copy(),
            "display_prices": current_market_cache["display_prices"].copy(),
            "trends": current_market_cache["trends"].copy(),
            "mops_prices": current_market_cache["mops_prices"].copy(),
            "mops_display": current_market_cache["mops_display"].copy(),
            "mops_trends": current_market_cache["mops_trends"].copy(),
            "crypto": current_market_cache["crypto"].copy(),
            "last_update": current_market_cache["last_update"],
            "wti_gauge": current_market_cache["wti_gauge"],
            "brent_gauge": current_market_cache["brent_gauge"],
            "mogas_gauge": current_market_cache["mogas_gauge"],
            "gasoline_gauge": current_market_cache["gasoline_gauge"],
            "binance_report": current_market_cache["binance_report"],
            "admin_output": current_market_cache["admin_output"],
        }
    return render_template_string(DASHBOARD_HTML, data=snapshot)

@app.route('/api/market')
def api_market():
    update_dashboard_data(refresh_crypto=True)
    with cache_lock:
        return jsonify(current_market_cache)

@bot.message_handler(commands=['start'])
def handle_start(m):
    try:
        report = generate_btc_eth_ai_report()
        bot.send_message(m.chat.id, report)
    except Exception as e:
        bot.reply_to(m, f"⚠️ Error: {e}")

@bot.message_handler(commands=['checkmail'])
def handle_checkmail(m):
    if MAIL_ADMIN_CHAT_ID and m.chat.id != MAIL_ADMIN_CHAT_ID:
        return
    threading.Thread(target=check_unread_emails_once, daemon=True).start()
    bot.reply_to(m, "📧 Inbox ကို စစ်ဆေးနေပါတယ်...")

@bot.message_handler(commands=['editmail'])
def handle_editmail(m):
    parts = (m.text or "").split(maxsplit=2)
    if len(parts) < 3:
        bot.reply_to(m, "အသုံးပြုပုံ: /editmail <id> <reply စာသားအသစ်>")
        return
    pid, new_text = parts[1].strip(), parts[2].strip()
    with mail_lock:
        item = PENDING_EMAILS.get(pid)
        if not item or item["status"] != "pending":
            bot.reply_to(m, "Pending mail ID မတွေ့ပါ။")
            return
        item["draft"] = new_text
        snapshot = dict(item)
    notify_telegram_mail_draft(snapshot)

@bot.callback_query_handler(func=lambda call: call.data.startswith(("mail_send:", "mail_skip:")))
def handle_mail_callback(call):
    action, pid = call.data.split(":", 1)
    with mail_lock:
        item = PENDING_EMAILS.get(pid)
        if not item or item["status"] != "pending":
            bot.answer_callback_query(call.id, "ဒီ mail ကို လုပ်ဆောင်ပြီးပါပြီ (သို့) မရှိတော့ပါ။")
            return
        snapshot = dict(item)

    if action == "mail_skip":
        with mail_lock:
            PENDING_EMAILS[pid]["status"] = "skipped"
        bot.answer_callback_query(call.id, "Skip လုပ်ပြီးပါပြီ။")
        bot.edit_message_text(
            f"❌ Skipped Email\nFrom: {snapshot['from_addr']}\nSubject: {snapshot['subject']}",
            call.message.chat.id,
            call.message.message_id,
        )
        return

    try:
        send_smtp_reply(snapshot, snapshot["draft"])
        with mail_lock:
            PENDING_EMAILS[pid]["status"] = "sent"
        bot.answer_callback_query(call.id, "✅ Reply ပို့ပြီးပါပြီ!")
        bot.edit_message_text(
            f"✅ Reply Sent!\nTo: {snapshot['from_addr']}\nSubject: Re: {snapshot['subject']}\n\n{snapshot['draft']}",
            call.message.chat.id,
            call.message.message_id,
        )
    except Exception as e:
        bot.answer_callback_query(call.id, f"Error: {e}")

@bot.message_handler(func=lambda m: True)
def handle_telegram_updates(m):
    if not m.text:
        return
    txt = m.text.strip()
    if txt.startswith("/"):
        return

    try:
        mops_updated = parse_and_update_mops_from_text(txt)
        mm_admin = translate_for_admin_output(txt)

        with cache_lock:
            current_market_cache["admin_output"] = mm_admin
            current_market_cache["last_update"] = time.strftime("%I:%M %p")

        reply_parts = ["✅ Dashboard မှာ မြန်မာဘာသာပြန် Update ထည့်ပေးပြီးပါပြီ။"]
        if mops_updated:
            reply_parts.append("⛽ MOPS Update:\n• " + "\n• ".join(mops_updated))
        reply_parts.append(f"✍️ ADMIN OUTPUT:\n{mm_admin}")
        bot.reply_to(m, "\n\n".join(reply_parts))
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

def auto_4h_loop():
    while True:
        time.sleep(14400)
        try:
            update_dashboard_data(refresh_crypto=True)
            with cache_lock:
                prices_snap = current_market_cache["prices"].copy()
            ai_news_txt = update_ai_analysis(prices_snap)
            with cache_lock:
                current_market_cache["ai_news"] = ai_news_txt
            if GROUP_CHAT_ID != 0:
                bot.send_message(GROUP_CHAT_ID, ai_news_txt)
            if CRYPTO_PRIVATE_CHAT_ID != 0:
                report = generate_btc_eth_ai_report()
                bot.send_message(CRYPTO_PRIVATE_CHAT_ID, report)
            print("Auto 4H report & dashboard sync completed.", flush=True)
        except Exception as e:
            print(f"Auto 4H loop error: {e}", flush=True)

def start_background_services():
    threading.Thread(target=polling_worker, daemon=True).start()
    threading.Thread(target=auto_4h_loop, daemon=True).start()
    threading.Thread(target=mail_watcher_loop, daemon=True).start()

start_background_services()

if __name__ == "__main__":
    app.run(host='0.0.0.0', port=int(os.environ.get("PORT", 10000)))
