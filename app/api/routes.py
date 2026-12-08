import re
import shutil
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app import database as db
from app.config import settings
from app.schemas import AnalyzeRequest, BatchRenderRequest, DramaAnalysisPlan, DramaCreate
from app.services.ffmpeg_renderer import check_ffmpeg_available, probe_duration
from app.services.gemini_analyzer import analyze_drama_with_gemini
from app.services.job_worker import render_queue

router = APIRouter(prefix="/api", tags=["drama-studio"])


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^\w\-. \u4e00-\u9fff]+", "_", name).strip()
    return cleaned or "episode.mp4"


@router.get("/health")
def health_check():
    ffmpeg_info = check_ffmpeg_available()
    gemini_ready = bool(
        settings.gemini_api_key.strip()
        and settings.gemini_api_key.strip() != "your_gemini_api_key_here"
    )
    return {
        "status": "ok",
        "gemini_ready": gemini_ready,
        "gemini_model": settings.gemini_model,
        "ffmpeg_ready": ffmpeg_info["ffmpeg"],
        "ffprobe_ready": ffmpeg_info["ffprobe"],
        "max_render_workers": settings.max_render_workers,
    }


@router.get("/dramas")
def list_dramas():
    return {"items": db.list_dramas()}


@router.post("/dramas")
def create_drama(payload: DramaCreate):
    drama = db.create_drama(
        title=payload.title.strip(),
        genre=payload.genre.strip(),
        description=payload.description.strip(),
        cta_text=payload.cta_text.strip(),
    )
    return drama


@router.get("/dramas/{drama_id}")
def get_drama(drama_id: int):
    drama = db.get_drama(drama_id)
    if not drama:
        raise HTTPException(status_code=404, detail="剧目不存在")
    return drama


@router.post("/dramas/{drama_id}/episodes")
async def upload_episode(
    drama_id: int,
    episode_no: int = Form(..., ge=1),
    file: UploadFile = File(...),
):
    drama = db.get_drama(drama_id)
    if not drama:
        raise HTTPException(status_code=404, detail="剧目不存在")

    drama_dir = settings.uploads_dir / f"drama_{drama_id}"
    drama_dir.mkdir(parents=True, exist_ok=True)
    safe_name = _safe_filename(file.filename or f"ep_{episode_no}.mp4")
    target_path = drama_dir / f"ep_{episode_no:03d}_{safe_name}"

    with open(target_path, "wb") as out:
        shutil.copyfileobj(file.file, out)

    duration_sec = probe_duration(target_path)
    ep = db.add_episode(
        drama_id=drama_id,
        episode_no=episode_no,
        filename=safe_name,
        file_path=str(target_path),
        duration_sec=duration_sec,
    )
    return ep


@router.post("/dramas/{drama_id}/analyze")
def analyze_drama(drama_id: int, payload: AnalyzeRequest):
    drama = db.get_drama(drama_id)
    if not drama:
        raise HTTPException(status_code=404, detail="剧目不存在")
    if not drama["episodes"]:
        raise HTTPException(status_code=400, detail="请先上传至少 1 集视频后再执行 AI 拆剧")

    try:
        plan, source = analyze_drama_with_gemini(
            drama,
            drama["episodes"],
            use_demo_fallback=payload.use_demo_fallback,
            custom_instruction=payload.custom_instruction,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    saved = db.save_analysis_plan(drama_id, plan.model_dump(), source=source)
    return saved


@router.put("/dramas/{drama_id}/plan")
def update_drama_plan(drama_id: int, plan: DramaAnalysisPlan):
    drama = db.get_drama(drama_id)
    if not drama:
        raise HTTPException(status_code=404, detail="剧目不存在")
    saved = db.save_analysis_plan(drama_id, plan.model_dump(), source="manual_edited")
    return saved


@router.post("/jobs/batch")
def create_batch_render_jobs(payload: BatchRenderRequest):
    drama = db.get_drama(payload.drama_id)
    if not drama:
        raise HTTPException(status_code=404, detail="剧目不存在")
    if not drama.get("analysis_plan"):
        raise HTTPException(status_code=400, detail="该剧目尚未完成 AI 拆剧，请先拆剧后再批量渲染")

    config = payload.model_dump(exclude={"drama_id", "mode", "variant_count"})
    created_jobs = []
    for idx in range(1, payload.variant_count + 1):
        job = db.create_render_job(
            drama_id=payload.drama_id,
            mode=payload.mode,
            variant_index=idx,
            config=config,
        )
        render_queue.enqueue(job["id"])
        created_jobs.append(job)

    return {"created": len(created_jobs), "jobs": created_jobs}


@router.get("/jobs")
def list_jobs(drama_id: Optional[int] = None):
    return {"items": db.list_render_jobs(drama_id=drama_id)}


@router.get("/jobs/{job_id}/download")
def download_job_output(job_id: int):
    job = db.get_render_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="任务不存在")
    if job["status"] != "completed" or not job.get("output_path"):
        raise HTTPException(status_code=400, detail="成片尚未生成完成")
    out_path = Path(job["output_path"])
    if not out_path.exists():
        raise HTTPException(status_code=404, detail="成片文件已被清理或不存在")
    return FileResponse(
        path=out_path,
        media_type="video/mp4",
        filename=job["output_filename"] or out_path.name,
    )
