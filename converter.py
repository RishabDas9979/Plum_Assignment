import os
import json
import requests
from pathlib import Path

try:
    import fitz  # PyMuPDF
except Exception:
    fitz = None

try:
    from PIL import Image
    import pytesseract
except Exception:
    Image = None
    pytesseract = None


def extract_text(file_path: str) -> str:
    p = Path(file_path)
    suffix = p.suffix.lower()
    if suffix == ".pdf" and fitz is not None:
        doc = fitz.open(str(p))
        parts = []
        for page in doc:
            parts.append(page.get_text())
        return "\n".join(parts)

    if suffix in (".png", ".jpg", ".jpeg") and Image is not None and pytesseract is not None:
        img = Image.open(p)
        text = pytesseract.image_to_string(img)
        return text

    # fallback: read as text file
    try:
        return p.read_text(encoding="utf-8")
    except Exception:
        return ""


def call_claude(prompt: str) -> str:
    key = os.getenv("CLAUDE_API_KEY") or os.getenv("ANTHROPIC_ADMIN_API_KEY")
    if not key:
        return ""
    url = "https://api.anthropic.com/v1/complete"
    headers = {
        "X-Api-Key": key,
        "anthropic-version": "2023-06-01",
        "Content-Type": "application/json",
    }
    payload = {
        "model": "claude-2",
        "prompt": prompt,
        "max_tokens_to_sample": 1500,
    }
    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=60)
        resp.raise_for_status()
        data = resp.json()
        # many Anthropic responses include 'completion' or 'text' field
        if isinstance(data, dict):
            if "completion" in data:
                return data["completion"]
            if "text" in data:
                return data["text"]
            for v in data.values():
                if isinstance(v, str) and len(v) > 0:
                    return v
        return resp.text
    except Exception:
        return ""


def parse_with_claude(text: str) -> dict:
    prompt = (
        "Extract structured invoice data from the following document text. "
        "Return only valid JSON with the keys: patient_name, provider_name, invoice_number, "
        "invoice_date, currency, total_amount, items (array of {description, amount}).\n\n"
        "Document text:\n" + text + "\n\n"
        "Respond with JSON only."
    )
    completion = call_claude(prompt)
    if not completion:
        return {"raw_text": text}
    try:
        start = completion.find("{")
        end = completion.rfind("}")
        if start != -1 and end != -1 and end > start:
            snippet = completion[start:end+1]
            return json.loads(snippet)
    except Exception:
        pass
    return {"extraction": completion, "raw_text": text}


def convert(file_path: str, job_id: str) -> dict:
    text = extract_text(file_path)
    if not text:
        return {"job_id": job_id, "status": "failed", "error": "no text extracted"}
    if os.getenv("CLAUDE_API_KEY") or os.getenv("ANTHROPIC_ADMIN_API_KEY"):
        parsed = parse_with_claude(text)
        result = {"job_id": job_id, "status": "processed", "extracted": parsed}
        return result
    return {"job_id": job_id, "status": "processed", "raw_text": text}
