from concurrent.futures import ThreadPoolExecutor

from app import database as db
from app.config import settings
from app.services.ffmpeg_renderer import render_variant


class RenderJobQueue:
    def __init__(self, max_workers: int) -> None:
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="ffmpeg-worker")

    def enqueue(self, job_id: int) -> None:
        self._executor.submit(self._run_job, job_id)

    def _run_job(self, job_id: int) -> None:
        job = db.get_render_job(job_id)
        if not job:
            return

        drama = db.get_drama(job["drama_id"])
        if not drama or not drama.get("analysis_plan"):
            db.update_render_job(
                job_id,
                status="failed",
                progress=0,
                message="缺少拆剧方案",
                error_msg="请先对该剧目执行 AI 拆剧，再发起渲染任务。",
            )
            return

        db.update_render_job(job_id, status="running", progress=5, message="开始准备素材")

        def _on_progress(pct: int, msg: str) -> None:
            db.update_render_job(job_id, progress=pct, message=msg)

        try:
            output_filename, output_path = render_variant(
                job_id=job_id,
                drama=drama,
                episodes=drama["episodes"],
                plan=drama["analysis_plan"],
                mode=job["mode"],
                variant_index=job["variant_index"],
                config=job["config"],
                progress_cb=_on_progress,
            )
            db.update_render_job(
                job_id,
                status="completed",
                progress=100,
                message="渲染完成，可预览或下载",
                output_filename=output_filename,
                output_path=str(output_path),
            )
        except Exception as exc:
            db.update_render_job(
                job_id,
                status="failed",
                message="渲染失败",
                error_msg=str(exc),
            )


render_queue = RenderJobQueue(max_workers=settings.max_render_workers)
