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
MAIL_ADMIN_CHAT_ID = int(os.getenv("MAIL_ADMIN_CHAT_ID", "1553473784").strip())
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "").strip()
MAIL_CHECK_INTERVAL = int(os.getenv("MAIL_CHECK_INTERVAL", "120").strip())

IMAP_HOST = "imap.gmail.com"
SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465

bot = telebot.TeleBot(TG_TOKEN, parse_mode="HTML")
app = Flask(__name__)

# mail_id -> dict(uid, from_addr, from_raw, subject, body, draft, status, tg_chat_id, tg_message_id)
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

        uids = (data[0] or b"").split()
        uids = uids[-limit:]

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


DASHBOARD_HTML = """
<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  <title>Mail Queue Dashboard</title>
  <style>
    body { font-family: sans-serif; background: #0f172a; color: #e2e8f0; padding: 24px; }
    .card { background: #1e293b; border-radius: 10px; padding: 18px; max-width: 820px; }
    .badge { padding: 3px 8px; border-radius: 6px; font-size: 12px; background: #334155; }
    .pending { background: #ca8a04; color: #0f172a; font-weight: bold; }
    .sent { background: #16a34a; color: #fff; }
    .skipped { background: #64748b; color: #fff; }
    table { width: 100%; border-collapse: collapse; margin-top: 12px; }
    th, td { text-align: left; padding: 8px; border-bottom: 1px solid #334155; font-size: 14px; }
    button { padding: 8px 14px; border: 0; border-radius: 6px; cursor: pointer; font-weight: bold; }
  </style>
</head>
<body>
  <div class="card">
    <h2>Unread Mail Queue</h2>
    <p id="summary">Loading...</p>
    <button onclick="refreshQueue()">Refresh Now</button>
    <table>
      <thead>
        <tr><th>ID</th><th>From</th><th>Subject</th><th>Status</th></tr>
      </thead>
      <tbody id="rows"></tbody>
    </table>
  </div>
  <script>
    async function refreshQueue() {
      const res = await fetch('/api/mails');
      const data = await res.json();
      document.getElementById('summary').textContent =
        `Pending: ${data.pending_count} | Total tracked: ${data.total_count}`;
      const tbody = document.getElementById('rows');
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
    refreshQueue();
    setInterval(refreshQueue, 15000);
  </script>
</body>
</html>
"""


@app.route("/")
def dashboard():
    return render_template_string(DASHBOARD_HTML)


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
