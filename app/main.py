from fastapi import FastAPI, UploadFile, File, BackgroundTasks, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
import uuid
import aiofiles
import json
import os
from dotenv import load_dotenv
load_dotenv()

UPLOAD_DIR = Path("uploads")
PROCESSED_DIR = Path("processed")
UPLOAD_DIR.mkdir(exist_ok=True)
PROCESSED_DIR.mkdir(exist_ok=True)

app = FastAPI()

# serve static frontend
static_dir = Path(__file__).parent / "static"
if static_dir.exists():
    # serve the SPA index.html when requesting the directory
    app.mount("/static", StaticFiles(directory=str(static_dir), html=True), name="static")


@app.get("/")
async def root():
    return {
        "status": "ok",
        "message": "Upload files at POST /upload, check results at GET /result/{job_id}",
        "docs": "/docs"
    }

async def process_file(file_path: str, job_id: str):
    # Run the converter to extract structured JSON (or raw text)
    from converter import convert
    from adjudicator import adjudicate
    policy = json.loads(Path("policy_terms.json").read_text(encoding="utf-8"))

    out_path = PROCESSED_DIR / f"{job_id}.json"
    # converter.convert is synchronous; run it in a thread via background task
    # but BackgroundTasks already runs this function in background, so call directly
    try:
        result = convert(file_path, job_id)
    except Exception as e:
        result = {"job_id": job_id, "status": "failed", "error": str(e)}

    async with aiofiles.open(out_path, "w") as f:
        await f.write(json.dumps(result))

    # If converter returned structured extracted data or raw_text that is JSON, try to adjudicate
    claim_obj = None
    if isinstance(result, dict) and "extracted" in result and isinstance(result["extracted"], dict):
        claim_obj = result["extracted"]
        # if extracted contains a raw_text string that itself is JSON, parse it
        if isinstance(claim_obj.get("raw_text"), str):
            try:
                parsed = json.loads(claim_obj.get("raw_text"))
                claim_obj = parsed
            except Exception:
                # keep claim_obj as-is
                pass
    else:
        # try to parse raw_text as JSON
        raw = result.get("raw_text") if isinstance(result, dict) else None
        if raw:
            try:
                claim_obj = json.loads(raw)
            except Exception:
                claim_obj = None

    if claim_obj and isinstance(claim_obj, dict):
        try:
            decision = adjudicate(claim_obj, policy)
        except Exception as e:
            decision = {"job_id": job_id, "status": "failed", "error": f"adjudicate error: {e}"}
        dec_path = PROCESSED_DIR / f"{job_id}_decision.json"
        async with aiofiles.open(dec_path, "w") as f:
            await f.write(json.dumps(decision))

@app.post("/upload")
async def upload(background: BackgroundTasks, file: UploadFile = File(...)):
    if file.content_type not in ("application/pdf","text/plain","image/png","image/jpeg"):
        raise HTTPException(status_code=400, detail="Unsupported file type")
    job_id = uuid.uuid4().hex
    filename = UPLOAD_DIR / f"{job_id}_{file.filename}"
    async with aiofiles.open(filename, "wb") as out_file:
        content = await file.read()
        await out_file.write(content)
    background.add_task(process_file, str(filename), job_id)
    return {"job_id": job_id, "filename": str(filename)}

@app.get("/result/{job_id}")
async def result(job_id: str):
    p = PROCESSED_DIR / f"{job_id}.json"
    if not p.exists():
        return JSONResponse({"status":"processing"}, status_code=202)
    async with aiofiles.open(p, "r") as f:
        data = await f.read()
    return JSONResponse(json.loads(data))


@app.post("/adjudicate")
async def adjudicate_endpoint(payload: dict):
    # lightweight endpoint to adjudicate a claim JSON using the adjudicator
    try:
        from adjudicator import adjudicate
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    res = adjudicate(payload, json.loads(Path("policy_terms.json").read_text(encoding="utf-8")))
    return JSONResponse(res)


@app.get("/test_cases")
async def get_test_cases():
    p = Path("test_cases.json")
    if not p.exists():
        raise HTTPException(status_code=404, detail="test_cases.json not found")
    return JSONResponse(json.loads(p.read_text(encoding="utf-8")))