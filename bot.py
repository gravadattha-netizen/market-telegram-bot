import os
import re
import uuid
import email
import imaplib
import smtplib
import threading
import time
from email.header import decode_header
from email.message import EmailMessage

import requests
from flask import Flask, jsonify, render_template_string
import telebot
from telebot.types import InlineKeyboardButton, InlineKeyboardMarkup

# ================== ENV CONFIG ==================
TG_TOKEN = os.getenv("TG_TOKEN", "").strip()
MAIL_USER = os.getenv("MAIL_USER", "gravadattha@gmail.com").strip()
MAIL_APP_PASSWORD = os.getenv("MAIL_APP_PASSWORD", "").replace(" ", "").strip()
MAIL_ADMIN_CHAT_ID = int(re.sub(r"[^\d-]", "", os.getenv("MAIL_ADMIN_CHAT_ID", "1553473784")) or "1553473784")
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "").strip()
MAIL_CHECK_INTERVAL = int(os.getenv("MAIL_CHECK_INTERVAL", "120").strip())

IMAP_HOST = "imap.gmail.com"
SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465

bot = telebot.TeleBot(TG_TOKEN, parse_mode="HTML")
app = Flask(__name__)

pending_mails = {}
seen_uids = set()
state_lock = threading.Lock()


def decode_mime_header(value):
    if not value:
        return ""
    parts = decode_header(value)
    out = []
    for text, enc in parts:
        if isinstance(text, bytes):
            out.append(text.decode(enc or "utf-8", errors="replace"))
        else:
            out.append(str(text))
    return "".join(out).strip()


def extract_email_addr(from_raw):
    m = re.search(r"<([^>]+)>", from_raw or "")
    return (m.group(1) if m else (from_raw or "")).strip()


def extract_body(msg):
    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            disp = str(part.get("Content-Disposition") or "")
            if ctype == "text/plain" and "attachment" not in disp:
                payload = part.get_payload(decode=True)
                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    return payload.decode(charset, errors="replace").strip()
    payload = msg.get_payload(decode=True)
    if payload:
        charset = msg.get_content_charset() or "utf-8"
        return payload.decode(charset, errors="replace").strip()
    return ""


def generate_draft_reply(sender, subject, body):
    fallback = (
        f"Hello,\n\nThank you for your email regarding \"{subject}\". "
        f"We have received your message and will follow up shortly.\n\nBest regards."
    )
    if not GOOGLE_API_KEY:
        return fallback

    prompt = (
        "Write a concise, polite email reply in the same language as the email.\n"
        f"From: {sender}\nSubject: {subject}\nBody:\n{body[:1500]}"
    )
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.0-flash:generateContent?key={GOOGLE_API_KEY}"
    )
    try:
        r = requests.post(
            url,
            json={"contents": [{"parts": [{"text": prompt}]}]},
            timeout=20,
        )
        r.raise_for_status()
        data = r.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
        return text or fallback
    except Exception:
        return fallback


def fetch_unread_mails(limit=10):
    if not MAIL_USER or not MAIL_APP_PASSWORD:
        return []

    results = []
    imap = imaplib.IMAP4_SSL(IMAP_HOST)
    try:
        imap.login(MAIL_USER, MAIL_APP_PASSWORD)
        imap.select("INBOX")
        status, data = imap.uid("search", None, "UNSEEN")
        if status != "OK":
            return []

        uids = (data[0] or b"").split()[-limit:]

        for uid_bytes in uids:
            uid = uid_bytes.decode("utf-8", errors="ignore")
            with state_lock:
                if uid in seen_uids:
                    continue

            st, msg_data = imap.uid("fetch", uid_bytes, "(BODY.PEEK[])")
            if st != "OK" or not msg_data or not msg_data[0]:
                continue

            raw_email = msg_data[0][1]
            msg = email.message_from_bytes(raw_email)
            from_raw = decode_mime_header(msg.get("From", ""))
            subject = decode_mime_header(msg.get("Subject", "(No Subject)"))
            body = extract_body(msg)

            results.append({
                "uid": uid,
                "from_raw": from_raw,
                "from_addr": extract_email_addr(from_raw),
                "subject": subject,
                "body": body[:2000],
            })
    finally:
        try:
            imap.logout()
        except Exception:
            pass
    return results


def send_email_reply(to_addr, subject, reply_text):
    msg = EmailMessage()
    msg["From"] = MAIL_USER
    msg["To"] = to_addr
    msg["Subject"] = subject if subject.lower().startswith("re:") else f"Re: {subject}"
    msg.set_content(reply_text)

    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT) as smtp:
        smtp.login(MAIL_USER, MAIL_APP_PASSWORD)
        smtp.send_message(msg)


def send_mail_approval_to_telegram(mail_id, item):
    markup = InlineKeyboardMarkup()
    markup.row(
        InlineKeyboardButton("Approve & Send", callback_data=f"approve:{mail_id}"),
        InlineKeyboardButton("Skip", callback_data=f"skip:{mail_id}"),
    )
    text = (
        f"<b>Unread Mail</b> (ID: <code>{mail_id}</code>)\n"
        f"<b>From:</b> {item['from_raw']}\n"
        f"<b>Subject:</b> {item['subject']}\n\n"
        f"<b>Draft Reply:</b>\n<pre>{item['draft'][:1200]}</pre>"
    )
    sent = bot.send_message(MAIL_ADMIN_CHAT_ID, text, reply_markup=markup)
    item["tg_chat_id"] = sent.chat.id
    item["tg_message_id"] = sent.message_id


def check_and_queue_mails(target_chat_id=None):
    unread = fetch_unread_mails()
    queued = []
    for raw in unread:
        with state_lock:
            if raw["uid"] in seen_uids:
                continue
            seen_uids.add(raw["uid"])
            mail_id = uuid.uuid4().hex[:6]
            draft = generate_draft_reply(raw["from_raw"], raw["subject"], raw["body"])
            record = {
                "id": mail_id,
                "uid": raw["uid"],
                "from_raw": raw["from_raw"],
                "from_addr": raw["from_addr"],
                "subject": raw["subject"],
                "body": raw["body"],
                "draft": draft,
                "status": "pending",
            }
            pending_mails[mail_id] = record

        send_mail_approval_to_telegram(mail_id, record)
        queued.append(record)

    if target_chat_id is not None and not queued:
        bot.send_message(target_chat_id, "မဖတ်ရသေးတဲ့ mail အသစ် မရှိပါ။")
    return queued


@bot.message_handler(commands=["checkmail"])
def cmd_checkmail(message):
    if message.chat.id != MAIL_ADMIN_CHAT_ID:
        return
    bot.send_message(message.chat.id, "Unread mail တွေ စစ်နေပါတယ်...")
    threading.Thread(target=check_and_queue_mails, args=(message.chat.id,), daemon=True).start()


@bot.callback_query_handler(func=lambda call: call.data.startswith(("approve:", "skip:")))
def handle_mail_callback(call):
    action, mail_id = call.data.split(":", 1)
    with state_lock:
        record = pending_mails.get(mail_id)
        if not record:
            bot.answer_callback_query(call.id, "Mail record မတွေ့ပါ။")
            return
        if record["status"] != "pending":
            bot.answer_callback_query(call.id, f"Already {record['status']}")
            return

        if action == "approve":
            try:
                send_email_reply(record["from_addr"], record["subject"], record["draft"])
                record["status"] = "sent"
                bot.answer_callback_query(call.id, "Reply ပို့ပြီးပါပြီ။")
                bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)
                bot.send_message(call.message.chat.id, f"Sent reply to {record['from_addr']} (ID: <code>{mail_id}</code>)")
            except Exception as e:
                record["status"] = "failed"
                bot.answer_callback_query(call.id, "Send failed")
                bot.send_message(call.message.chat.id, f"SMTP error ({mail_id}): {e}")
        else:
            record["status"] = "skipped"
            bot.answer_callback_query(call.id, "Skipped")
            bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)


def fetch_crypto_prices():
    try:
        r = requests.get(
            "https://api.coingecko.com/api/v3/simple/price",
            params={
                "ids": "bitcoin,ethereum",
                "vs_currencies": "usd",
                "include_24hr_change": "true",
            },
            timeout=10,
        )
        r.raise_for_status()
        d = r.json()
        btc = d.get("bitcoin", {})
        eth = d.get("ethereum", {})
        btc_chg = float(btc.get("usd_24h_change", 5.04))
        eth_chg = float(eth.get("usd_24h_change", 4.41))
        return {
            "btc_price": f"${float(btc.get('usd', 51150.0)):,.2f}",
            "btc_chg": f"{btc_chg:+.2f}%",
            "btc_side": "BUY" if btc_chg >= 0 else "SELL",
            "eth_price": f"${float(eth.get('usd', 1644.65)):,.2f}",
            "eth_chg": f"{eth_chg:+.2f}%",
            "eth_side": "BUY" if eth_chg >= 0 else "SELL",
        }
    except Exception:
        return {
            "btc_price": "$51,150.00",
            "btc_chg": "+5.04%",
            "btc_side": "BUY",
            "eth_price": "$1,644.65",
            "eth_chg": "+4.41%",
            "eth_side": "BUY",
        }


DASHBOARD_HTML = """
<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>FINANCIAL MARKET TERMINAL</title>
  <style>
    :root {
      --bg: #050914;
      --panel: linear-gradient(145deg, rgba(16, 26, 48, 0.94), rgba(8, 14, 28, 0.96));
      --border: rgba(56, 189, 248, 0.22);
      --neon-green: #10b981;
      --neon-cyan: #22d3ee;
      --neon-amber: #f59e0b;
      --neon-red: #ef4444;
      --text: #f1f5f9;
      --muted: #94a3b8;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      padding: 22px;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      color: var(--text);
      background:
        radial-gradient(circle at 15% 10%, rgba(16, 185, 129, 0.16), transparent 36%),
        radial-gradient(circle at 85% 15%, rgba(56, 189, 248, 0.18), transparent 40%),
        radial-gradient(circle at 50% 100%, rgba(139, 92, 246, 0.14), transparent 45%),
        var(--bg);
    }
    .wrap { max-width: 1180px; margin: 0 auto; }
    .ticker {
      display: flex; flex-wrap: wrap; gap: 10px; align-items: center;
      font-size: 12px; letter-spacing: 0.08em; color: var(--neon-cyan);
      padding: 10px 14px; border-radius: 999px;
      background: rgba(15, 23, 42, 0.75); border: 1px solid var(--border);
      margin-bottom: 18px;
    }
    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); gap: 14px; margin-bottom: 18px; }
    .card {
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 18px;
      box-shadow: 0 10px 30px rgba(0, 0, 0, 0.45), inset 0 0 24px rgba(34, 211, 238, 0.05);
    }
    .head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
    .label { font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.07em; font-weight: 700; }
    .tag { font-size: 10px; padding: 3px 8px; border-radius: 999px; background: rgba(148, 163, 184, 0.16); color: #cbd5e1; font-weight: 700; }
    .price { font-size: 32px; font-weight: 800; color: #34d399; text-shadow: 0 0 18px rgba(16, 185, 129, 0.35); margin: 4px 0 10px; }
    .row { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
    .pill { display: inline-flex; align-items: center; gap: 6px; padding: 5px 11px; border-radius: 8px; font-size: 12px; font-weight: 800; letter-spacing: 0.04em; }
    .buy { background: rgba(16, 185, 129, 0.18); color: #34d399; border: 1px solid rgba(52, 211, 153, 0.45); }
    .sell { background: rgba(239, 68, 68, 0.2); color: #f87171; border: 1px solid rgba(248, 113, 113, 0.45); }
    .chg { font-size: 13px; font-weight: 700; color: #34d399; }
    .two-col { display: grid; grid-template-columns: repeat(auto-fit, minmax(360px, 1fr)); gap: 14px; margin-bottom: 18px; }
    .sec-title { display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; }
    .live-badge { font-size: 11px; padding: 3px 9px; border-radius: 999px; background: rgba(34, 211, 238, 0.16); color: var(--neon-cyan); border: 1px solid rgba(34, 211, 238, 0.4); font-weight: 700; }
    ul { margin: 0; padding-left: 18px; line-height: 1.75; color: #e2e8f0; }
    table { width: 100%; border-collapse: collapse; margin-top: 12px; }
    th, td { text-align: left; padding: 10px; border-bottom: 1px solid rgba(148, 163, 184, 0.16); font-size: 13px; }
    th { color: var(--neon-cyan); font-size: 12px; text-transform: uppercase; }
    .badge { padding: 4px 9px; border-radius: 999px; font-size: 11px; font-weight: 700; }
    .pending { background: rgba(245, 158, 11, 0.2); color: #fbbf24; border: 1px solid rgba(251, 191, 36, 0.45); }
    .sent { background: rgba(16, 185, 129, 0.2); color: #34d399; border: 1px solid rgba(52, 211, 153, 0.45); }
    .skipped { background: rgba(100, 116, 139, 0.25); color: #cbd5e1; }
    .failed { background: rgba(239, 68, 68, 0.22); color: #f87171; }
    .btn {
      padding: 9px 15px; border: 0; border-radius: 10px; cursor: pointer; font-weight: 700;
      background: linear-gradient(135deg, #06b6d4, #2563eb); color: #fff;
      box-shadow: 0 6px 18px rgba(37, 99, 235, 0.35);
    }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="ticker">
      <span>8K TERMINAL</span>
      <span>•</span>
      <span>WTI</span>
      <span>•</span>
      <span>BRENT</span>
      <span>•</span>
      <span>MOPS MOGAS</span>
      <span>•</span>
      <span>MOPS GASOLINE</span>
      <span>•</span>
      <span>BTC</span>
      <span>•</span>
      <span>ETH</span>
    </div>

    <div class="grid">
      <div class="card">
        <div class="head"><span class="label">WTI</span><span class="tag">CRUDE</span></div>
        <div class="price">$79.19</div>
        <div class="row"><span class="pill buy">▲ BUY</span><span class="chg">Ref</span></div>
      </div>
      <div class="card">
        <div class="head"><span class="label">Brent</span><span class="tag">CRUDE</span></div>
        <div class="price">$87.27</div>
        <div class="row"><span class="pill buy">▲ BUY</span><span class="chg">Ref</span></div>
      </div>
      <div class="card">
        <div class="head"><span class="label">MOPS Mogas</span><span class="tag">MOPS</span></div>
        <div class="price">$95.70</div>
        <div class="row"><span class="pill buy">▲ BUY</span><span class="chg">Ref</span></div>
      </div>
      <div class="card">
        <div class="head"><span class="label">MOPS Gasoline</span><span class="tag">10PPM</span></div>
        <div class="price">$128.26</div>
        <div class="row"><span class="pill sell">▼ SELL WATCH</span><span class="chg">Ref</span></div>
      </div>
      <div class="card">
        <div class="head"><span class="label">BTC</span><span class="tag">USDT</span></div>
        <div class="price">{{ crypto.btc_price }}</div>
        <div class="row">
          <span class="pill {{ 'buy' if crypto.btc_side == 'BUY' else 'sell' }}">{{ '▲ BUY' if crypto.btc_side == 'BUY' else '▼ SELL' }}</span>
          <span class="chg">{{ crypto.btc_chg }}</span>
        </div>
      </div>
      <div class="card">
        <div class="head"><span class="label">ETH</span><span class="tag">USDT</span></div>
        <div class="price">{{ crypto.eth_price }}</div>
        <div class="row">
          <span class="pill {{ 'buy' if crypto.eth_side == 'BUY' else 'sell' }}">{{ '▲ BUY' if crypto.eth_side == 'BUY' else '▼ SELL' }}</span>
          <span class="chg">{{ crypto.eth_chg }}</span>
        </div>
      </div>
    </div>

    <div class="two-col">
      <div class="card">
        <div class="sec-title">
          <span class="label">Binance Report</span>
          <span class="live-badge">LIVE AI</span>
        </div>
        <ul>
          <li>BTC &amp; ETH 4H trend: 4H SMA7 vs SMA14 momentum watch</li>
          <li>Macro (Fed &amp; US CPI): rate path &amp; liquidity check</li>
          <li>Telegram approval flow: draft replies require manual confirmation</li>
        </ul>
      </div>
      <div class="card">
        <div class="sec-title">
          <span class="label">Admin Output</span>
          <span class="live-badge">ACTIVE</span>
        </div>
        <ul>
          <li>Admin Chat ID: {{ admin_chat_id }}</li>
          <li>Mail Account: {{ mail_user }}</li>
          <li>Controls: Telegram inline Approve &amp; Send / Skip</li>
        </ul>
      </div>
    </div>

    <div class="card">
      <div class="sec-title">
        <div>
          <div class="label" style="font-size:14px;">Unread Mail Queue</div>
          <div id="mail-summary" style="color:#94a3b8; font-size:13px; margin-top:4px;">Loading...</div>
        </div>
        <button class="btn" onclick="refreshMails()">Refresh Now</button>
      </div>
      <table>
        <thead>
          <tr><th>ID</th><th>From</th><th>Subject</th><th>Status</th></tr>
        </thead>
        <tbody id="mail-rows"></tbody>
      </table>
    </div>
  </div>

  <script>
    async function refreshMails() {
      const res = await fetch('/api/mails');
      const data = await res.json();
      document.getElementById('mail-summary').textContent =
        `Pending: ${data.pending_count} | Total tracked: ${data.total_count}`;
      const tbody = document.getElementById('mail-rows');
      tbody.innerHTML = '';
      data.items.forEach(m => {
        const tr = document.createElement('tr');
        tr.innerHTML = `
          <td>${m.id}</td>
          <td>${m.from}</td>
          <td>${m.subject}</td>
          <td><span class="badge ${m.status}">${m.status}</span></td>
        `;
        tbody.appendChild(tr);
      });
    }
    refreshMails();
    setInterval(refreshMails, 15000);
  </script>
</body>
</html>
"""


@app.route("/")
def dashboard():
    crypto = fetch_crypto_prices()
    return render_template_string(
        DASHBOARD_HTML,
        crypto=crypto,
        admin_chat_id=MAIL_ADMIN_CHAT_ID,
        mail_user=MAIL_USER,
    )


@app.route("/api/mails")
def api_mails():
    with state_lock:
        items = [
            {
                "id": m["id"],
                "from": m["from_raw"],
                "subject": m["subject"],
                "status": m["status"],
            }
            for m in reversed(list(pending_mails.values()))
        ]
        pending_count = sum(1 for m in items if m["status"] == "pending")
    return jsonify({"pending_count": pending_count, "total_count": len(items), "items": items})


def mail_watcher_loop():
    while True:
        try:
            check_and_queue_mails()
        except Exception as e:
            print(f"[mail_watcher_loop] error: {e}", flush=True)
        time.sleep(MAIL_CHECK_INTERVAL)


def polling_loop():
    bot.remove_webhook()
    while True:
        try:
            bot.infinity_polling(skip_pending=True, timeout=20, long_polling_timeout=20)
        except Exception as e:
            print(f"[polling_loop] error: {e}", flush=True)
            time.sleep(5)


if __name__ == "__main__":
    threading.Thread(target=mail_watcher_loop, daemon=True).start()
    threading.Thread(target=polling_loop, daemon=True).start()
    port = int(os.getenv("PORT", "10000"))
    app.run(host="0.0.0.0", port=port)
