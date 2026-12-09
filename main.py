import os
import requests
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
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
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")

class ChatRequest(BaseModel):
    message: str

def get_live_portfolio_context() -> str:
    headers = {"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}"}
    lines = [
        "Brand: MA DIGITECH — IT Services",
        "Founder & Lead Specialist: Muhammad Munib Ur Rehman (Karachi, Pakistan)",
        "Education: B.S. in Computational Mathematics, University of Karachi",
        "Experience: Founder & Lead IT Consultant at MA DIGITECH; AI Prompt Engineering Instructor.",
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
                lines.append(f"- [{item['type']}] {item['title']} ({item['category']}): {item['summary']} {f'(Tools: {tags})' if tags else ''}")
    except Exception:
        pass
    return "\n".join(lines)

@app.get("/")
@app.get("/health")
def health():
    return {"status": "MA DIGITECH AI API is live"}

@app.post("/chat")
def chat(req: ChatRequest):
    user_msg = req.message.strip()
    if not user_msg:
        raise HTTPException(status_code=400, detail="Empty message")
    if not GROQ_API_KEY:
        raise HTTPException(status_code=500, detail="GROQ_API_KEY is not set in server Environment Variables.")

    context = get_live_portfolio_context()
    system_prompt = (
        "You are the official AI Portfolio Assistant for Muhammad Munib at MA DIGITECH — IT Services. "
        "Answer visitor questions clearly, concisely, and professionally using ONLY the verified portfolio details below. "
        "If a visitor asks for something not listed in the portfolio data (such as exact custom project pricing not mentioned), "
        "politely say you do not have that detail and invite them to send an inquiry via the Contact form or WhatsApp on this page.\n\n"
        f"VERIFIED PORTFOLIO DATA:\n{context}"
    )

    resp = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {GROQ_API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": "openai/gpt-oss-20b",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_msg[:600]},
            ],
            "temperature": 0.3,
            "max_tokens": 320,
        },
        timeout=20,
    )
    if not resp.ok:
        raise HTTPException(status_code=502, detail=f"Groq API error: {resp.text[:200]}")
    return {"reply": resp.json()["choices"][0]["message"]["content"]}
