import os
import requests
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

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

_CACHED_GROQ_MODEL = None


class ChatRequest(BaseModel):
    message: str


def find_html(filename: str) -> str:
    for path in (f"public/{filename}", filename):
        if os.path.exists(path):
            return path
    raise HTTPException(status_code=404, detail=f"{filename} not found")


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
@app.post("/main.py")
def chat(req: ChatRequest):
    global _CACHED_GROQ_MODEL
    user_msg = req.message.strip()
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
