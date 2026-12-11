import os
import re
import requests
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

app = FastAPI(title="MA DIGITECH AI Portfolio API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

SUPABASE_URL = os.getenv("SUPABASE_URL", "https://fgxiegzyzelavqmbiamj.supabase.co")
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "sb_publishable_lXnYjIzdxjCdfb3pBtfqog_UOuoD7Tt")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip().strip('"').strip("'")
RESEND_API_KEY = os.getenv("RESEND_API_KEY", "").strip().strip('"').strip("'")
ADMIN_INBOX = "mmunibarain@gmail.com"

_CACHED_GROQ_MODEL = None

DISPOSABLE_DOMAINS = {
    "mailinator.com", "tempmail.com", "temp-mail.org", "10minutemail.com",
    "guerrillamail.com", "guerrillamailblock.com", "yopmail.com", "trashmail.com",
    "sharklasers.com", "getnada.com", "dispostable.com", "fakeinbox.com",
    "maildrop.cc", "throwawaymail.com", "mintemail.com", "emailondeck.com",
    "mohmal.com", "tempail.com", "burnermail.io", "trash-mail.com",
    "example.com", "example.org", "example.net", "test.com", "invalid.com",
    "fake.com", "none.com", "noemail.com", "sample.com",
}

FAKE_LOCAL_PARTS = {
    "test", "testing", "fake", "spam", "asdf", "qwerty", "123", "1234",
    "12345", "123456", "abc", "abcd", "none", "null", "noreply", "no-reply",
    "admin", "user", "demo", "aaa", "zzz", "xxx", "bot",
}

SPAM_PATTERNS = (
    "http://", "https://", "www.", "seo service", "backlinks", "crypto giveaway",
    "casino", "viagra", "cialis", "whatsapp bulk", "telegram promo", "forex signal",
    "earn money fast", "click here", "loan offer",
)


def find_html(filename: str) -> str:
    for path in (f"public/{filename}", filename):
        if os.path.exists(path):
            return path
    raise HTTPException(status_code=404, detail=f"{filename} not found")


def authenticate_sender_email(email: str) -> tuple[bool, str]:
    email = email.strip().lower()
    if not re.match(r"^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$", email):
        return False, "Please enter a valid email address."

    local, domain = email.rsplit("@", 1)
    if local in FAKE_LOCAL_PARTS or len(local) < 2 or re.fullmatch(r"(.)\1{3,}", local):
        return False, "Please use your real work or personal email address."

    if domain in DISPOSABLE_DOMAINS or any(domain.endswith("." + d) for d in DISPOSABLE_DOMAINS):
        return False, "Disposable or temporary email addresses are not accepted."

    try:
        dns_resp = requests.get(
            f"https://dns.google/resolve?name={domain}&type=MX",
            timeout=5,
        )
        if dns_resp.ok:
            dns_data = dns_resp.json()
            if dns_data.get("Status") != 0 or not dns_data.get("Answer"):
                return False, f"The email domain '@{domain}' cannot receive emails. Please check for typos."
    except Exception:
        pass

    return True, ""


def get_live_portfolio_context() -> str:
    headers = {"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}"}
    lines = [
        "Identity: MA DIGITECH (also written M.A. DigiTech) is the IT services brand founded and led by Muhammad Munib (full legal name: Muhammad Munib Ur Rehman), based in Karachi, Pakistan.",
        "Important Rule: MA DIGITECH, M.A. DigiTech, Muhammad Munib, and Muhammad Munib Ur Rehman represent the exact same brand and founder—NEVER refer to 'the MA DIGITECH team', and NEVER use the words 'solo', 'one-person', or 'freelancer'.",
        "Education: B.S. in Computational Mathematics, University of Karachi.",
        "Roles: Founder & IT Services Specialist at MA DIGITECH; AI Prompt Engineering Instructor.",
        "Core Services: Web Development, AI Solutions & Prompt Engineering, Graphic Design & Branding, Video Editing, Content Writing, Social Media Marketing.",
    ]
    try:
        r = requests.get(
            f"{SUPABASE_URL}/rest/v1/portfolio_items?status=eq.Published&select=type,title,category,summary,tags",
            headers=headers,
            timeout=5,
        )
        if r.ok and r.json():
            lines.append("\nLive Published Portfolio Items:")
            for item in r.json():
                tags = ", ".join(item.get("tags") or [])
                lines.append(
                    f"- [{item['type']}] {item['title']} ({item['category']}): {item['summary']} {f'(Tools: {tags})' if tags else ''}"
                )
    except Exception:
        pass
    return "\n".join(lines)


def get_candidate_models(headers: dict) -> list:
    if _CACHED_GROQ_MODEL:
        return [_CACHED_GROQ_MODEL]

    r = requests.get("https://api.groq.com/openai/v1/models", headers=headers, timeout=10)
    if not r.ok:
        raise HTTPException(status_code=502, detail=f"Groq models error: {r.text[:200]}")

    all_ids = [m.get("id", "") for m in r.json().get("data", []) if m.get("id")]
    skip = ("whisper", "tts", "orpheus", "guard", "safeguard", "playai", "embed")
    chat_ids = [m for m in all_ids if not any(w in m.lower() for w in skip)]

    preferred = [
        "meta-llama/llama-4-maverick-17b-128e-instruct",
        "meta-llama/llama-4-scout-17b-16e-instruct",
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
        "qwen/qwen3-32b",
        "llama-3.1-8b-instant",
    ]
    ordered = [m for m in preferred if m in chat_ids] + [m for m in chat_ids if m not in preferred]
    if not ordered:
        raise HTTPException(status_code=502, detail="No active chat models enabled in your Groq Console.")
    return ordered[:4]


def process_chat(user_msg: str) -> dict:
    global _CACHED_GROQ_MODEL
    user_msg = user_msg.strip()
    if not user_msg:
        raise HTTPException(status_code=400, detail="Empty message")
    if not GROQ_API_KEY:
        raise HTTPException(status_code=500, detail="GROQ_API_KEY is not set in Vercel Environment Variables.")

    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }
    context = get_live_portfolio_context()
    system_prompt = (
        "You are the official AI Portfolio Assistant for MA DIGITECH — IT Services, founded and led by Muhammad Munib Ur Rehman (Muhammad Munib). "
        "Speak as the MA DIGITECH AI Assistant (do not claim to be Muhammad Munib himself), and treat MA DIGITECH, M.A. DigiTech, Muhammad Munib, and Muhammad Munib Ur Rehman as the exact same brand and founder. "
        "NEVER say 'the MA DIGITECH team', and NEVER use the words 'solo', 'one-person', or 'freelancer'. "
        "Answer visitor questions clearly, concisely, and professionally using ONLY the verified portfolio details below. "
        "If a visitor asks for something not listed in the portfolio data (such as exact custom project pricing not mentioned), "
        "politely say you do not have that detail and invite them to send an inquiry via the Contact form or WhatsApp on this page.\n\n"
        f"VERIFIED PORTFOLIO DATA:\n{context}"
    )

    last_error = "No Groq model responded"
    for model_id in get_candidate_models(headers):
        resp = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers=headers,
            json={
                "model": model_id,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_msg[:600]},
                ],
                "temperature": 0.3,
                "max_tokens": 320,
            },
            timeout=20,
        )
        if resp.ok:
            _CACHED_GROQ_MODEL = model_id
            return {"reply": resp.json()["choices"][0]["message"]["content"]}
        _CACHED_GROQ_MODEL = None
        last_error = resp.text[:200]

    raise HTTPException(status_code=502, detail=f"Groq API error: {last_error}")


def process_inquiry(data: dict) -> dict:
    if str(data.get("hp", "")).strip():
        raise HTTPException(status_code=400, detail="Spam submission blocked.")

    try:
        elapsed_ms = int(data.get("elapsed", 5000))
    except (TypeError, ValueError):
        elapsed_ms = 5000
    if elapsed_ms < 2000:
        raise HTTPException(status_code=400, detail="Please take a moment to review your inquiry before submitting.")

    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    service = str(data.get("service", "General Inquiry")).strip()
    brief = str(data.get("brief", "")).strip()

    if len(name) < 2 or name.isdigit() or re.fullmatch(r"(.)\1{3,}", name.lower()):
        raise HTTPException(status_code=400, detail="Please enter your real full name.")

    is_valid_email, email_err = authenticate_sender_email(email)
    if not is_valid_email:
        raise HTTPException(status_code=400, detail=email_err)

    if len(brief) < 12:
        raise HTTPException(status_code=400, detail="Please describe your project goals (at least 12 characters).")

    combined_lower = f"{name} {brief}".lower()
    if any(pat in combined_lower for pat in SPAM_PATTERNS):
        raise HTTPException(status_code=400, detail="Spam or promotional links are not permitted in inquiries.")

    if not RESEND_API_KEY:
        raise HTTPException(status_code=500, detail="Email delivery is not configured yet (missing RESEND_API_KEY).")

    safe_name = name.replace("<", "&lt;").replace(">", "&gt;")
    safe_email = email.replace("<", "&lt;").replace(">", "&gt;")
    safe_service = service.replace("<", "&lt;").replace(">", "&gt;")
    safe_brief = brief.replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br>")

    mail_resp = requests.post(
        "https://api.resend.com/emails",
        headers={
            "Authorization": f"Bearer {RESEND_API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "from": "MA DIGITECH Portfolio <onboarding@resend.dev>",
            "to": [ADMIN_INBOX],
            "reply_to": email,
            "subject": f"New MA DIGITECH Inquiry: {service} — {name}",
            "html": (
                f"<div style='font-family:Arial,sans-serif;max-width:600px;padding:20px;border:1px solid #e2e8f0;border-radius:10px;'>"
                f"<h2 style='color:#0ea5e9;margin-top:0;'>New Verified Client Inquiry — MA DIGITECH</h2>"
                f"<p><strong>Full Name:</strong> {safe_name}</p>"
                f"<p><strong>Verified Email:</strong> <a href='mailto:{safe_email}'>{safe_email}</a></p>"
                f"<p><strong>Service Needed:</strong> {safe_service}</p>"
                f"<p><strong>Project Brief:</strong></p>"
                f"<div style='background:#f8fafc;padding:14px;border-radius:8px;border-left:4px solid #0ea5e9;'>{safe_brief}</div>"
                f"<p style='color:#64748b;font-size:12px;margin-top:16px;'>Hit Reply in Gmail to respond directly to {safe_name}.</p>"
                f"</div>"
            ),
        },
        timeout=15,
    )

    if not mail_resp.ok:
        try:
            err_msg = mail_resp.json().get("message") or mail_resp.text[:160]
        except Exception:
            err_msg = mail_resp.text[:160]
        raise HTTPException(status_code=502, detail=f"Resend ({mail_resp.status_code}): {err_msg}")

    return {"ok": True, "message": "Inquiry received — we will reply within 24 hours."}


@app.get("/")
@app.get("/index.html")
def serve_home():
    return FileResponse(find_html("index.html"))


@app.get("/admin")
@app.get("/admin.html")
def serve_admin():
    return FileResponse(find_html("admin.html"))


@app.get("/health")
def health():
    return {"status": "MA DIGITECH AI API is live"}


@app.post("/chat")
def chat_route(payload: dict):
    return process_chat(str(payload.get("message", "")))


@app.post("/inquiry")
def inquiry_route(payload: dict):
    return process_inquiry(payload)


@app.post("/main.py")
async def vercel_gateway(request: Request):
    payload = await request.json()
    if "email" in payload:
        return process_inquiry(payload)
    return process_chat(str(payload.get("message", "")))
