# Virtualizing Humans — Mass Mailer

A lightweight, Mailmeteor-inspired mass mailing web application built with **Python + FastAPI** for sending personalized conference follow-up emails from `virtualizinghumans.ai` to 95–100+ recipients in one click.

## Features

- **CSV Upload & Column Auto-Detection**: Drag & drop or paste a CSV (`firstname`, `email`, plus any extra columns like `company`). Edit names/emails inline or remove rows before sending.
- **Rich Text Email Editor**: Edit subject and formatted email body (bold, italic, underline, lists, links, or raw HTML toggle) with clickable merge tags (`{{firstname}}`, `{{firstname|there}}`, and any CSV column).
- **Live Recipient Preview & Test Email**: Step through each recipient (`Dear Nandini, ...`) and send a single test email to your own inbox before launching.
- **One-Click Mass Send & Delivery Report**: Sends personalized multipart emails (HTML + plain text) with configurable pacing, live progress tracking, stop/cancel support, and downloadable CSV delivery report.
- **Multi-Provider Support**: Works with **SMTP** (Google Workspace, Zoho, Gmail App Password), **Resend API**, **SendGrid API**, or **Dry Run** test mode.

## Local Development

```powershell
# 1. Copy environment config and fill in your SMTP or API key
copy .env.example .env

# 2. Run the server
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Open `http://localhost:8000` in your browser.

## Deploying to Render

1. Push this repository to GitHub or GitLab.
2. In the [Render Dashboard](https://dashboard.render.com), click **New + → Blueprint** (to use `render.yaml`) or **New + → Web Service**:
   - **Runtime**: Python 3
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path**: `/health`
3. Set Environment Variables in Render:
   - `DEFAULT_FROM_NAME`: `Virtualizing Humans`
   - `DEFAULT_FROM_EMAIL`: `askus@virtualizinghumans.ai` (or your sender address)
   - `MAIL_PROVIDER`: `smtp`, `resend`, or `sendgrid`
   - If using **SMTP** (e.g., Google Workspace): set `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_USERNAME=you@virtualizinghumans.ai`, `SMTP_PASSWORD=<16-char Google App Password>`, `SMTP_USE_TLS=true`.
   - If using **Resend** (recommended for Render cloud hosting): set `MAIL_PROVIDER=resend` and `RESEND_API_KEY=re_...` after verifying `virtualizinghumans.ai` in Resend.
   - If using **SendGrid**: set `MAIL_PROVIDER=sendgrid` and `SENDGRID_API_KEY=SG....`.

> **Tip for `virtualizinghumans.ai` Deliverability:** Make sure your domain DNS has valid **SPF** and **DKIM** records for whichever provider (Google Workspace, Resend, or SendGrid) you use so all 95–100 conference follow-ups land in the primary inbox.
