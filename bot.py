import os
import re
import uuid
import html
import email
import imaplib
import socket
import smtplib
import threading
import time
import xml.etree.ElementTree as ET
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
MAIL_ADMIN_CHAT_ID = int(
    re.sub(r"[^\d-]", "", os.getenv("MAIL_ADMIN_CHAT_ID", "1553473784")) or "1553473784"
)
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "").strip()
RESEND_API_KEY = os.getenv("RESEND_API_KEY", "").strip()
MAIL_FROM_OVERRIDE = os.getenv("MAIL_FROM_OVERRIDE", "").strip()

MAIL_CHECK_INTERVAL = int(os.getenv("MAIL_CHECK_INTERVAL", "120").strip())
NEWS_REFRESH_INTERVAL = int(os.getenv("NEWS_REFRESH_INTERVAL", "300").strip())

# Admin Output placeholders: (     ) နေရာတွင် ဖြည့်ရန်
ADMIN_LOCATION_PLACEHOLDER = os.getenv("ADMIN_LOCATION_PLACEHOLDER", "(     )").strip() or "(     )"
ADMIN_QR_STATION_COUNT = os.getenv("ADMIN_QR_STATION_COUNT", "၁၉၇၅").strip() or "၁၉၇၅"
ADMIN_EXTRA_NOTE = os.getenv("ADMIN_EXTRA_NOTE", "(     )").strip() or "(     )"

IMAP_HOST = "imap.gmail.com"
SMTP_HOST = "smtp.gmail.com"
SMTP_SSL_PORT = 465
SMTP_TLS_PORT = 587

bot = telebot.TeleBot(TG_TOKEN, parse_mode="HTML")
app = Flask(__name__)

pending_mails = {}
seen_uids = set()
state_lock = threading.Lock()
last_mail_check = {
    "checked_at": "Never",
    "unread_count": 0,
    "has_mail": False,
    "message": "Not checked yet",
}
binance_news_cache = {
    "updated_at": "Never",
    "source": "Fallback",
    "items": [
        {
            "title": "BTC နှင့် ETH 4H လမ်းကြောင်းကို SMA7 / SMA14 ဖြင့် စောင့်ကြည့်နေပါသည်",
            "orig_title": "BTC & ETH 4H momentum watch (SMA7 / SMA14)",
            "link": "https://www.binance.com/en/square",
            "published": "Live Sync",
        },
        {
            "title": "US CPI၊ Fed အတိုးနှုန်းနှင့် ရေနံ/MOPS ဆက်စပ်မှုကို စောင့်ကြည့်နေပါသည်",
            "orig_title": "Macro watch: US CPI, Fed rates & oil/MOPS correlation",
            "link": "https://www.coindesk.com/",
            "published": "Live Sync",
        },
    ],
}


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


def call_gemini(prompt, timeout=20):
    if not GOOGLE_API_KEY:
        return ""
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.0-flash:generateContent?key={GOOGLE_API_KEY}"
    )
    r = requests.post(
        url,
        json={"contents": [{"parts": [{"text": prompt}]}]},
        timeout=timeout,
    )
    r.raise_for_status()
    data = r.json()
    return data["candidates"][0]["content"]["parts"][0]["text"].strip()


def generate_draft_reply(sender, subject, body):
    fallback = (
        f"Hello,\n\nThank you for your email regarding \"{subject}\". "
        f"We have received your message and will follow up shortly.\n\nBest regards."
    )
    prompt = (
        "Write a concise, polite email reply in the same language as the email.\n"
        f"From: {sender}\nSubject: {subject}\nBody:\n{body[:1500]}"
    )
    try:
        text = call_gemini(prompt, timeout=20)
        return text or fallback
    except Exception:
        return fallback


def translate_headlines_to_myanmar(items):
    if not items or not GOOGLE_API_KEY:
        return [
            {
                "title": it["title"],
                "orig_title": it["title"],
                "link": it["link"],
                "published": it["published"],
            }
            for it in items
        ]

    numbered = "\n".join(f"{idx + 1}. {it['title']}" for idx, it in enumerate(items))
    prompt = (
        "Translate each crypto/finance headline below into natural, accurate Burmese (Myanmar). "
        "Keep tickers (BTC, ETH, AI, NSA, Fed, CPI) and numbers clear. "
        "Return ONLY the translated lines, one per line, in the exact same order without numbering.\n\n"
        f"{numbered}"
    )
    try:
        raw_out = call_gemini(prompt, timeout=25)
        lines = [ln.strip() for ln in raw_out.splitlines() if ln.strip()]
        cleaned = [re.sub(r"^\d+[\).\-\s]+", "", ln).strip() for ln in lines]
        out = []
        for idx, it in enumerate(items):
            mm_title = cleaned[idx] if idx < len(cleaned) and cleaned[idx] else it["title"]
            out.append({
                "title": mm_title,
                "orig_title": it["title"],
                "link": it["link"],
                "published": it["published"],
            })
        return out
    except Exception:
        return [
            {
                "title": it["title"],
                "orig_title": it["title"],
                "link": it["link"],
                "published": it["published"],
            }
            for it in items
        ]


def fetch_binance_updates(limit=6):
    feeds = [
        ("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/"),
        ("Cointelegraph", "https://cointelegraph.com/rss"),
    ]
    collected = []
    used_source = None

    for source_name, feed_url in feeds:
        try:
            r = requests.get(feed_url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            root = ET.fromstring(r.content)
            items = []
            for item in root.findall(".//item")[:limit]:
                title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "#").strip()
                pub = (item.findtext("pubDate") or "").strip()
                if title:
                    items.append({"title": title, "link": link, "published": pub[:22]})
            if items:
                collected = items
                used_source = source_name
                break
        except Exception:
            continue

    now_str = time.strftime("%Y-%m-%d %H:%M:%S")
    if collected:
        translated = translate_headlines_to_myanmar(collected[:limit])
        with state_lock:
            binance_news_cache["updated_at"] = now_str
            binance_news_cache["source"] = f"{used_source} • MM"
            binance_news_cache["items"] = translated
    else:
        with state_lock:
            binance_news_cache["updated_at"] = now_str
            binance_news_cache["source"] = "Cached / Fallback"

    with state_lock:
        return {
            "updated_at": binance_news_cache["updated_at"],
            "source": binance_news_cache["source"],
            "items": list(binance_news_cache["items"]),
        }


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


def _resolve_ipv4_host(host, port):
    infos = socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM)
    if not infos:
        raise OSError(f"No IPv4 address for {host}:{port}")
    return infos[0][4][0]


def send_email_reply(to_addr, subject, reply_text):
    re_subject = subject if subject.lower().startswith("re:") else f"Re: {subject}"

    # 1) Resend HTTPS API (bypasses Render outbound SMTP port blocks)
    if RESEND_API_KEY:
        sender = MAIL_FROM_OVERRIDE or "onboarding@resend.dev"
        payload = {
            "from": sender,
            "to": [to_addr],
            "subject": re_subject,
            "text": reply_text,
        }
        if MAIL_USER:
            payload["reply_to"] = MAIL_USER

        r = requests.post(
            "https://api.resend.com/emails",
            headers={
                "Authorization": f"Bearer {RESEND_API_KEY}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=20,
        )
        if not r.ok:
            raise RuntimeError(f"Resend {r.status_code}: {r.text[:300]}")
        return

    # 2) Fallback SMTP attempts if RESEND_API_KEY is not set
    if not MAIL_USER or not MAIL_APP_PASSWORD:
        raise RuntimeError("RESEND_API_KEY or Gmail SMTP credentials missing")

    msg = EmailMessage()
    msg["From"] = MAIL_USER
    msg["To"] = to_addr
    msg["Subject"] = re_subject
    msg.set_content(reply_text)

    errors = []
    for label, port, use_ssl in [
        ("SSL465-IPv4", SMTP_SSL_PORT, True),
        ("TLS587-IPv4", SMTP_TLS_PORT, False),
    ]:
        try:
            ip4 = _resolve_ipv4_host(SMTP_HOST, port)
            if use_ssl:
                with smtplib.SMTP_SSL(ip4, port, timeout=20) as smtp:
                    smtp.ehlo()
                    smtp.login(MAIL_USER, MAIL_APP_PASSWORD)
                    smtp.send_message(msg)
            else:
                with smtplib.SMTP(ip4, port, timeout=20) as smtp:
                    smtp.ehlo()
                    smtp.starttls()
                    smtp.ehlo()
                    smtp.login(MAIL_USER, MAIL_APP_PASSWORD)
                    smtp.send_message(msg)
            return
        except Exception as e:
            errors.append(f"{label}: {e}")

    raise RuntimeError(" | ".join(errors))


def send_mail_approval_to_telegram(mail_id, item):
    markup = InlineKeyboardMarkup()
    markup.row(
        InlineKeyboardButton("Approve & Send", callback_data=f"approve:{mail_id}"),
        InlineKeyboardButton("Skip", callback_data=f"skip:{mail_id}"),
    )
    safe_from = html.escape(item["from_raw"])
    safe_subj = html.escape(item["subject"])
    safe_draft = html.escape(item["draft"][:1200])

    text = (
        f"<b>Unread Mail</b> (ID: <code>{mail_id}</code>)\n"
        f"<b>From:</b> {safe_from}\n"
        f"<b>Subject:</b> {safe_subj}\n\n"
        f"<b>Draft Reply:</b>\n<pre>{safe_draft}</pre>"
    )
    sent = bot.send_message(MAIL_ADMIN_CHAT_ID, text, reply_markup=markup)
    item["tg_chat_id"] = sent.chat.id
    item["tg_message_id"] = sent.message_id


def check_and_queue_mails(target_chat_id=None, notify_if_empty=False):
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

    now_str = time.strftime("%Y-%m-%d %H:%M:%S")
    with state_lock:
        pending_now = sum(1 for m in pending_mails.values() if m["status"] == "pending")
        last_mail_check.update({
            "checked_at": now_str,
            "unread_count": len(queued),
            "has_mail": len(queued) > 0 or pending_now > 0,
            "message": (
                f"Mail အသစ် {len(queued)} စောင် တွေ့ပါတယ်"
                if queued
                else "မဖတ်ရသေးတဲ့ mail အသစ် မရှိပါ"
            ),
        })

    if not queued and (target_chat_id is not None or notify_if_empty):
        chat_id = target_chat_id if target_chat_id is not None else MAIL_ADMIN_CHAT_ID
        bot.send_message(chat_id, f"မဖတ်ရသေးတဲ့ mail အသစ် မရှိပါ။ ({now_str})")

    return queued


@bot.message_handler(commands=["checkmail"])
def cmd_checkmail(message):
    if message.chat.id != MAIL_ADMIN_CHAT_ID:
        return
    bot.send_message(message.chat.id, "Unread mail တွေ စစ်နေပါတယ်...")
    threading.Thread(
        target=check_and_queue_mails,
        args=(message.chat.id, True),
        daemon=True,
    ).start()


@bot.callback_query_handler(func=lambda call: call.data.startswith(("approve:", "skip:")))
def handle_mail_callback(call):
    action, mail_id = call.data.split(":", 1)

    def safe_answer(text, show_alert=False):
        try:
            bot.answer_callback_query(call.id, text, show_alert=show_alert)
        except Exception:
            pass

    with state_lock:
        record = pending_mails.get(mail_id)
        if not record:
            safe_answer("Mail record မတွေ့ပါ။")
            return
        if record["status"] != "pending":
            safe_answer(f"Already {record['status']}")
            return

        if action == "approve":
            try:
                send_email_reply(record["from_addr"], record["subject"], record["draft"])
                record["status"] = "sent"
                safe_answer("Reply ပို့ပြီးပါပြီ။")
                try:
                    bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)
                except Exception:
                    pass
                bot.send_message(
                    call.message.chat.id,
                    f"Sent reply to {html.escape(record['from_addr'])} (ID: <code>{mail_id}</code>)",
                )
            except Exception as e:
                record["status"] = "failed"
                safe_answer("Send failed")
                bot.send_message(call.message.chat.id, f"Mail send error ({mail_id}): {html.escape(str(e))}")
        else:
            record["status"] = "skipped"
            safe_answer("Skipped")
            try:
                bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)
            except Exception:
                pass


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
<html lang="my">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1" />
  <title>8K QUAD-COLOR MARKET TERMINAL</title>
  <style>
    :root {
      --bg: #050811;
      --yellow: #facc15;
      --green: #22c55e;
      --red: #ef4444;
      --blue: #3b82f6;
      --text: #f8fafc;
      --muted: #cbd5e1;
    }
    * { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
    body {
      margin: 0; padding: 12px; color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background:
        radial-gradient(circle at 8% 10%, rgba(250, 204, 21, 0.20), transparent 36%),
        radial-gradient(circle at 92% 14%, rgba(59, 130, 246, 0.22), transparent 38%),
        radial-gradient(circle at 18% 92%, rgba(34, 197, 94, 0.18), transparent 40%),
        radial-gradient(circle at 86% 88%, rgba(239, 68, 68, 0.18), transparent 42%),
        var(--bg);
      min-height: 100vh;
    }
    .wrap { max-width: 1180px; margin: 0 auto; }

    .ticker {
      display: flex; flex-direction: column; gap: 8px;
      padding: 12px 14px; border-radius: 16px; margin-bottom: 14px;
      background: linear-gradient(120deg,
        rgba(250, 204, 21, 0.16),
        rgba(34, 197, 94, 0.14),
        rgba(59, 130, 246, 0.18),
        rgba(239, 68, 68, 0.16)
      );
      border: 1.5px solid rgba(250, 204, 21, 0.55);
      box-shadow: 0 0 24px rgba(59, 130, 246, 0.22);
    }
    .ticker-main {
      font-size: 12px; font-weight: 900; letter-spacing: 0.06em;
      background: linear-gradient(90deg, var(--yellow), var(--green), var(--blue), var(--red));
      -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    }
    .ticker-sub { font-size: 12px; font-weight: 700; color: #fef08a; }

    .grid { display: grid; grid-template-columns: 1fr; gap: 12px; margin-bottom: 14px; }
    @media (min-width: 560px) { .grid { grid-template-columns: repeat(2, 1fr); } }
    @media (min-width: 980px) {
      body { padding: 22px; }
      .grid { grid-template-columns: repeat(3, 1fr); gap: 14px; }
      .ticker { flex-direction: row; align-items: center; justify-content: space-between; }
    }

    .card {
      position: relative; border-radius: 16px; padding: 15px;
      background: linear-gradient(160deg, rgba(15, 23, 42, 0.94), rgba(6, 10, 20, 0.98));
      border: 1px solid rgba(148, 163, 184, 0.28);
      box-shadow: 0 10px 26px rgba(0, 0, 0, 0.5);
      overflow: hidden;
    }
    .card.c-yellow { border-color: rgba(250, 204, 21, 0.65); }
    .card.c-green  { border-color: rgba(34, 197, 94, 0.65); }
    .card.c-red    { border-color: rgba(239, 68, 68, 0.65); }
    .card.c-blue   { border-color: rgba(59, 130, 246, 0.70); }
    .card::before {
      content: ""; position: absolute; inset: 0 0 auto 0; height: 3px;
      background: linear-gradient(90deg, var(--yellow), var(--green), var(--blue), var(--red));
    }

    .head { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 6px; }
    .label { font-size: 12px; font-weight: 900; letter-spacing: 0.08em; text-transform: uppercase; color: var(--yellow); }
    .tag {
      font-size: 10px; font-weight: 800; padding: 3px 8px; border-radius: 999px;
      background: rgba(59, 130, 246, 0.22); color: #bfdbfe; border: 1px solid rgba(59, 130, 246, 0.55);
    }
    .price { font-size: 30px; font-weight: 900; margin: 4px 0 10px; color: #ffffff; }
    .c-yellow .price { color: var(--yellow); }
    .c-green .price  { color: #4ade80; }
    .c-red .price    { color: #f87171; }
    .c-blue .price   { color: #60a5fa; }

    .row { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
    .pill { padding: 5px 11px; border-radius: 999px; font-size: 11px; font-weight: 900; letter-spacing: 0.05em; }
    .buy  { background: rgba(34, 197, 94, 0.22); color: #86efac; border: 1px solid rgba(34, 197, 94, 0.75); }
    .sell { background: rgba(239, 68, 68, 0.24); color: #fca5a5; border: 1px solid rgba(239, 68, 68, 0.75); }
    .chg  { font-size: 12px; font-weight: 800; color: #93c5fd; }

    .two-col { display: grid; grid-template-columns: 1fr; gap: 12px; margin-bottom: 14px; }
    @media (min-width: 820px) { .two-col { grid-template-columns: repeat(2, 1fr); gap: 14px; } }

    .sec-title { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 8px; }
    .live-badge {
      font-size: 10px; font-weight: 900; padding: 4px 9px; border-radius: 999px;
      background: rgba(250, 204, 21, 0.2); color: #fef08a; border: 1px solid rgba(250, 204, 21, 0.6);
    }
    ul { margin: 0; padding-left: 18px; line-height: 1.7; font-size: 13px; color: var(--muted); }
    .news-list li { margin-bottom: 8px; }
    .news-list a { color: #f8fafc; text-decoration: none; font-weight: 700; }
    .news-list a:hover { color: #fef08a; text-decoration: underline; }
    .news-orig { display: block; color: #94a3b8; font-size: 11px; margin-top: 2px; }
    .news-meta { color: #86efac; font-size: 11px; margin-left: 4px; }

    .admin-box {
      padding: 12px; border-radius: 12px;
      background: rgba(59, 130, 246, 0.12); border: 1px solid rgba(250, 204, 21, 0.45);
      color: #fef08a; font-size: 13px; font-weight: 700; line-height: 1.65; margin-bottom: 10px;
    }

    .mail-head { display: flex; flex-direction: column; gap: 10px; }
    @media (min-width: 600px) { .mail-head { flex-direction: row; justify-content: space-between; align-items: center; } }
    .btn {
      width: 100%; padding: 11px 16px; border: 0; border-radius: 12px; cursor: pointer;
      font-weight: 900; font-size: 13px; color: #050811;
      background: linear-gradient(90deg, var(--yellow), var(--green), #38bdf8);
      box-shadow: 0 6px 18px rgba(59, 130, 246, 0.35);
    }
    @media (min-width: 600px) { .btn { width: auto; } }

    .table-wrap { width: 100%; overflow-x: auto; margin-top: 10px; }
    table { width: 100%; border-collapse: collapse; min-width: 480px; }
    th, td { text-align: left; padding: 10px 8px; border-bottom: 1px solid rgba(148, 163, 184, 0.2); font-size: 12px; }
    th { color: var(--yellow); text-transform: uppercase; letter-spacing: 0.06em; }
    .badge { padding: 4px 9px; border-radius: 999px; font-size: 11px; font-weight: 800; }
    .pending { background: rgba(250, 204, 21, 0.22); color: #fef08a; border: 1px solid rgba(250, 204, 21, 0.65); }
    .sent    { background: rgba(34, 197, 94, 0.22); color: #86efac; border: 1px solid rgba(34, 197, 94, 0.65); }
    .skipped { background: rgba(59, 130, 246, 0.22); color: #93c5fd; border: 1px solid rgba(59, 130, 246, 0.65); }
    .failed  { background: rgba(239, 68, 68, 0.24); color: #fca5a5; border: 1px solid rgba(239, 68, 68, 0.65); }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="ticker">
      <div class="ticker-main">8K QUAD TERMINAL • WTI • BRENT • MOPS MOGAS ($96.89 / $113.44) • BTC • ETH</div>
      <div class="ticker-sub" id="mail-banner">Checking mail status...</div>
    </div>

    <div class="grid">
      <div class="card c-yellow">
        <div class="head"><span class="label">WTI</span><span class="tag">CRUDE</span></div>
        <div class="price">$79.19</div>
        <div class="row"><span class="pill buy">BUY</span><span class="chg">Ref</span></div>
      </div>

      <div class="card c-green">
        <div class="head"><span class="label">Brent</span><span class="tag">CRUDE</span></div>
        <div class="price">$87.27</div>
        <div class="row"><span class="pill buy">BUY</span><span class="chg">Ref</span></div>
      </div>

      <div class="card c-blue">
        <div class="head"><span class="label">MOPS Mogas (A)</span><span class="tag">MOPS</span></div>
        <div class="price">$96.89</div>
        <div class="row"><span class="pill buy">BUY</span><span class="chg">Updated</span></div>
      </div>

      <div class="card c-red">
        <div class="head"><span class="label">MOPS Mogas (B)</span><span class="tag">MOPS</span></div>
        <div class="price">$113.44</div>
        <div class="row"><span class="pill sell">SELL WATCH</span><span class="chg">Updated</span></div>
      </div>

      <div class="card c-green">
        <div class="head"><span class="label">BTC</span><span class="tag">USDT</span></div>
        <div class="price">{{ crypto.btc_price }}</div>
        <div class="row">
          <span class="pill {{ 'buy' if crypto.btc_side == 'BUY' else 'sell' }}">{{ crypto.btc_side }}</span>
          <span class="chg">{{ crypto.btc_chg }}</span>
        </div>
      </div>

      <div class="card c-blue">
        <div class="head"><span class="label">ETH</span><span class="tag">USDT</span></div>
        <div class="price">{{ crypto.eth_price }}</div>
        <div class="row">
          <span class="pill {{ 'buy' if crypto.eth_side == 'BUY' else 'sell' }}">{{ crypto.eth_side }}</span>
          <span class="chg">{{ crypto.eth_chg }}</span>
        </div>
      </div>
    </div>

    <div class="two-col">
      <div class="card c-yellow">
        <div class="sec-title">
          <span class="label">Binance Report (မြန်မာဘာသာပြန်)</span>
          <span class="live-badge" id="news-meta">LIVE SYNC</span>
        </div>
        <ul class="news-list" id="binance-news-list">
          <li>သတင်းများကို မြန်မာဘာသာပြန်နေပါသည်...</li>
        </ul>
      </div>

      <div class="card c-blue">
        <div class="sec-title">
          <span class="label">Admin Output</span>
          <span class="live-badge">ACTIVE</span>
        </div>
        <div class="admin-box">
          လောလောဆယ် {{ admin_location }} မှာ မြန်မာတစ်နိုင်ငံလုံး QR စနစ်ဖြင့်ရောင်းချနေသော စက်သုံးဆီဆိုင်ပေါင်း ({{ admin_qr_count }}) ဆိုင်ရှိနေပါသည်
        </div>
        <ul>
          <li>Admin Note: {{ admin_note }}</li>
          <li>Admin Chat ID: {{ admin_chat_id }}</li>
          <li>Mail Account: {{ mail_user }}</li>
        </ul>
      </div>
    </div>

    <div class="card c-green">
      <div class="mail-head">
        <div>
          <div class="label" style="font-size:14px;">Unread Mail Queue</div>
          <div id="mail-summary" style="color:#fde047; font-size:12px; font-weight:700; margin-top:4px;">Loading...</div>
        </div>
        <button class="btn" onclick="refreshAll()">Refresh Now</button>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr><th>ID</th><th>From</th><th>Subject</th><th>Status</th></tr>
          </thead>
          <tbody id="mail-rows"></tbody>
        </table>
      </div>
    </div>
  </div>

  <script>
    async function refreshNews() {
      try {
        const res = await fetch('/api/binance-news');
        const data = await res.json();
        document.getElementById('news-meta').textContent = `${data.source} • ${(data.updated_at || '').slice(11)}`;
        const ul = document.getElementById('binance-news-list');
        ul.innerHTML = '';
        (data.items || []).forEach(n => {
          const li = document.createElement('li');
          const safeHref = (n.link || '#').replace(/"/g, '&quot;');
          const origHtml = n.orig_title && n.orig_title !== n.title
            ? `<span class="news-orig">${n.orig_title}</span>`
            : '';
          li.innerHTML = `<a href="${safeHref}" target="_blank" rel="noopener">${n.title}</a><span class="news-meta">${n.published || ''}</span>${origHtml}`;
          ul.appendChild(li);
        });
      } catch (e) {
        document.getElementById('news-meta').textContent = 'OFFLINE';
      }
    }

    async function refreshMails() {
      const res = await fetch('/api/mails');
      const data = await res.json();
      const statusMsg = data.has_mail
        ? `Pending: ${data.pending_count} | Total tracked: ${data.total_count}`
        : `မဖတ်ရသေးတဲ့ mail မရှိပါ (Last check: ${data.checked_at})`;
      document.getElementById('mail-summary').textContent = statusMsg;
      document.getElementById('mail-banner').textContent = data.has_mail
        ? `Mail Pending: ${data.pending_count}`
        : `No Unread Mail`;

      const tbody = document.getElementById('mail-rows');
      tbody.innerHTML = '';
      if (!data.items.length) {
        const tr = document.createElement('tr');
        tr.innerHTML = `<td colspan="4" style="color:#cbd5e1;">မဖတ်ရသေးတဲ့ mail မရှိပါ။ (${data.checked_at})</td>`;
        tbody.appendChild(tr);
        return;
      }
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

    function refreshAll() {
      refreshNews();
      refreshMails();
    }

    refreshAll();
    setInterval(refreshMails, 15000);
    setInterval(refreshNews, 120000);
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
        admin_location=ADMIN_LOCATION_PLACEHOLDER,
        admin_qr_count=ADMIN_QR_STATION_COUNT,
        admin_note=ADMIN_EXTRA_NOTE,
    )


@app.route("/api/binance-news")
def api_binance_news():
    with state_lock:
        payload = {
            "updated_at": binance_news_cache["updated_at"],
            "source": binance_news_cache["source"],
            "items": list(binance_news_cache["items"]),
        }
    return jsonify(payload)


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
        has_mail = pending_count > 0 or len(items) > 0
        checked_at = last_mail_check["checked_at"]
    return jsonify({
        "has_mail": has_mail,
        "pending_count": pending_count,
        "total_count": len(items),
        "checked_at": checked_at,
        "items": items,
    })


def mail_watcher_loop():
    while True:
        try:
            check_and_queue_mails(notify_if_empty=False)
        except Exception as e:
            print(f"[mail_watcher_loop] error: {e}", flush=True)
        time.sleep(MAIL_CHECK_INTERVAL)


def news_watcher_loop():
    while True:
        try:
            fetch_binance_updates()
        except Exception as e:
            print(f"[news_watcher_loop] error: {e}", flush=True)
        time.sleep(NEWS_REFRESH_INTERVAL)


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
    threading.Thread(target=news_watcher_loop, daemon=True).start()
    threading.Thread(target=polling_loop, daemon=True).start()
    port = int(os.getenv("PORT", "10000"))
    app.run(host="0.0.0.0", port=port)
