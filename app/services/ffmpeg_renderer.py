import random
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable, Optional

from app.config import settings
from app.services.subtitle_builder import build_ass_subtitles
from app.services.tts_service import TimedSentence, synthesize_narration


def check_ffmpeg_available() -> dict[str, Any]:
    ffmpeg_ok = shutil.which(settings.ffmpeg_path) is not None or Path(settings.ffmpeg_path).exists()
    ffprobe_ok = shutil.which(settings.ffprobe_path) is not None or Path(settings.ffprobe_path).exists()
    return {
        "ffmpeg": ffmpeg_ok,
        "ffprobe": ffprobe_ok,
        "ffmpeg_path": settings.ffmpeg_path,
        "ffprobe_path": settings.ffprobe_path,
    }


def probe_duration(media_path: Path) -> float:
    if not media_path.exists():
        return 0.0
    cmd = [
        settings.ffprobe_path,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(media_path),
    ]
    try:
        out = subprocess.check_output(cmd, stderr=subprocess.DEVNULL, text=True).strip()
        return round(float(out), 2)
    except Exception:
        return 0.0


def _run_ffmpeg(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if proc.returncode != 0:
        tail = "\n".join(proc.stderr.splitlines()[-12:])
        raise RuntimeError(f"FFmpeg 执行失败:\n{tail}")


def _escape_filter_path(path: Path) -> str:
    posix = path.resolve().as_posix()
    return posix.replace(":", r"\:").replace("'", r"\'")


def _resolve_episode_path(episodes_map: dict[int, dict[str, Any]], episode_no: int) -> Path:
    ep = episodes_map.get(episode_no)
    if not ep:
        ep = next(iter(episodes_map.values()))
    p = Path(ep["file_path"])
    if not p.exists():
        raise FileNotFoundError(f"分集原片不存在: {p}")
    return p


def _cut_and_normalize_segment(
    src_path: Path,
    start_sec: float,
    end_sec: float,
    out_path: Path,
    *,
    speed: float = 1.0,
    zoom: float = 1.0,
    brightness: float = 0.0,
    contrast: float = 1.0,
    saturation: float = 1.0,
) -> Path:
    dur = max(0.8, end_sec - start_sec)
    scaled_w = int(round(1080 * zoom))
    scaled_h = int(round(1920 * zoom))
    scaled_w += scaled_w % 2
    scaled_h += scaled_h % 2

    vf_parts = [
        f"scale={scaled_w}:{scaled_h}:force_original_aspect_ratio=increase",
        "crop=1080:1920",
        "fps=30",
        f"eq=brightness={brightness:.3f}:contrast={contrast:.3f}:saturation={saturation:.3f}",
        f"setpts=PTS/{speed:.4f}",
    ]
    af_parts = [
        "aresample=44100",
        f"atempo={speed:.4f}",
    ]

    cmd = [
        settings.ffmpeg_path,
        "-y",
        "-ss",
        f"{start_sec:.3f}",
        "-t",
        f"{dur:.3f}",
        "-i",
        str(src_path),
        "-vf",
        ",".join(vf_parts),
        "-af",
        ",".join(af_parts),
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "23",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-ar",
        "44100",
        "-ac",
        "2",
        "-b:a",
        "128k",
        str(out_path),
    ]
    _run_ffmpeg(cmd)
    return out_path


def _concat_segments(segment_paths: list[Path], out_path: Path, work_dir: Path) -> Path:
    list_file = work_dir / "concat_list.txt"
    lines = [f"file '{p.resolve().as_posix()}'\n" for p in segment_paths]
    list_file.write_text("".join(lines), encoding="utf-8")

    cmd = [
        settings.ffmpeg_path,
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(list_file),
        "-c",
        "copy",
        str(out_path),
    ]
    _run_ffmpeg(cmd)
    return out_path


def _build_cta_outro(cta_text: str, out_path: Path, work_dir: Path, duration: float = 2.2) -> Path:
    cta_ass = work_dir / "cta_outro.ass"
    build_ass_subtitles(
        cta_ass,
        sentences=[
            TimedSentence(
                text=cta_text or "点击左下角看全集，结局太解气！",
                start_sec=0.0,
                end_sec=duration,
            )
        ],
        keywords=["左下角", "全集", "大结局", "免费看", "点击"],
        top_banner_text="👇 精彩未完待续 👇",
        total_duration=duration,
    )
    ass_escaped = _escape_filter_path(cta_ass)
    cmd = [
        settings.ffmpeg_path,
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c=#0F172A:s=1080x1920:r=30:d={duration}",
        "-f",
        "lavfi",
        "-i",
        f"anullsrc=channel_layout=stereo:sample_rate=44100:d={duration}",
        "-vf",
        f"ass='{ass_escaped}'",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "23",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-ar",
        "44100",
        "-ac",
        "2",
        "-b:a",
        "128k",
        "-shortest",
        str(out_path),
    ]
    _run_ffmpeg(cmd)
    return out_path


def render_variant(
    *,
    job_id: int,
    drama: dict[str, Any],
    episodes: list[dict[str, Any]],
    plan: dict[str, Any],
    mode: str,
    variant_index: int,
    config: dict[str, Any],
    progress_cb: Optional[Callable[[int, str], None]] = None,
) -> tuple[str, Path]:
    def _report(pct: int, msg: str) -> None:
        if progress_cb:
            progress_cb(pct, msg)

    env = check_ffmpeg_available()
    if not env["ffmpeg"]:
        raise RuntimeError(
            "未检测到 FFmpeg，请先安装 FFmpeg 并加入系统 PATH，或在 .env 中配置 FFMPEG_PATH。"
        )
    if not episodes:
        raise ValueError("剧目下没有可用的分集视频。")

    episodes_map = {int(ep["episode_no"]): ep for ep in episodes}
    work_dir = settings.tmp_dir / f"job_{job_id}"
    if work_dir.exists():
        shutil.rmtree(work_dir, ignore_errors=True)
    work_dir.mkdir(parents=True, exist_ok=True)

    try:
        enable_dedup = bool(config.get("enable_dedup", True))
        rng = random.Random(job_id * 1009 + variant_index * 37)
        speed = round(rng.uniform(1.03, 1.06), 3) if enable_dedup else 1.0
        zoom = round(rng.uniform(1.04, 1.08), 3) if enable_dedup else 1.0
        brightness = round(rng.uniform(-0.02, 0.03), 3) if enable_dedup else 0.0
        contrast = round(rng.uniform(0.98, 1.05), 3) if enable_dedup else 1.0
        saturation = round(rng.uniform(1.00, 1.08), 3) if enable_dedup else 1.0

        hooks = plan.get("hooks") or []
        main_clips = plan.get("main_clips") or []
        cliffhanger = plan.get("cliffhanger")
        keywords = plan.get("highlight_keywords") or []

        chosen_hook = hooks[(variant_index - 1) % len(hooks)] if hooks else None
        top_banner_text = ""
        if config.get("show_top_banner", True):
            top_banner_text = (
                chosen_hook.get("top_title", "")
                if chosen_hook
                else f"《{drama.get('title', '爆款短剧')}》全程高能！"
            )

        clip_specs: list[dict[str, Any]] = []
        if chosen_hook:
            clip_specs.append(chosen_hook)
        clip_specs.extend(main_clips)
        if cliffhanger:
            clip_specs.append(cliffhanger)

        if not clip_specs:
            first_ep = episodes[0]
            clip_specs.append(
                {
                    "episode_no": first_ep["episode_no"],
                    "start_sec": 0.0,
                    "end_sec": min(25.0, float(first_ep.get("duration_sec") or 25.0)),
                }
            )

        _report(15, "正在裁剪并标准化高能剧情片段")
        seg_paths: list[Path] = []
        for idx, spec in enumerate(clip_specs):
            src = _resolve_episode_path(episodes_map, int(spec["episode_no"]))
            seg_out = work_dir / f"seg_{idx:02d}.mp4"
            _cut_and_normalize_segment(
                src,
                float(spec["start_sec"]),
                float(spec["end_sec"]),
                seg_out,
                speed=speed,
                zoom=zoom,
                brightness=brightness,
                contrast=contrast,
                saturation=saturation,
            )
            seg_paths.append(seg_out)
            pct = 15 + int(35 * (idx + 1) / max(1, len(clip_specs)))
            _report(pct, f"已完成第 {idx + 1}/{len(clip_specs)} 个片段去重标准化")

        merged_raw = work_dir / "merged_raw.mp4"
        _concat_segments(seg_paths, merged_raw, work_dir)
        merged_dur = probe_duration(merged_raw) or 30.0

        styled_video = work_dir / "styled_body.mp4"

        if mode == "narration_mix":
            _report(58, "正在合成爽剧解说配音与动态字幕")
            script = (plan.get("narration_script") or "").strip()
            if not script:
                raise ValueError("拆剧方案中缺少解说词（narration_script），请先编辑或重新拆剧。")

            narration_mp3 = work_dir / "narration.mp3"
            timed_sentences = synthesize_narration(
                script,
                narration_mp3,
                voice=config.get("tts_voice", "zh-CN-YunxiNeural"),
                rate=config.get("tts_rate", "+12%"),
            )
            narration_dur = probe_duration(narration_mp3) or merged_dur

            ass_path = work_dir / "narration.ass"
            build_ass_subtitles(
                ass_path,
                sentences=timed_sentences,
                keywords=keywords,
                top_banner_text=top_banner_text,
                total_duration=narration_dur,
            )
            ass_escaped = _escape_filter_path(ass_path)
            orig_vol = float(config.get("original_audio_volume", 0.18))

            _report(74, "正在混音并烧录爆款大字字幕")
            cmd = [
                settings.ffmpeg_path,
                "-y",
                "-stream_loop",
                "-1",
                "-i",
                str(merged_raw),
                "-i",
                str(narration_mp3),
                "-t",
                f"{narration_dur:.3f}",
                "-filter_complex",
                (
                    f"[0:v]ass='{ass_escaped}'[vout];"
                    f"[0:a]volume={orig_vol:.2f}[a0];"
                    f"[1:a]volume=1.15[a1];"
                    f"[a0][a1]amix=inputs=2:duration=shortest:dropout_transition=2[aout]"
                ),
                "-map",
                "[vout]",
                "-map",
                "[aout]",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "22",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-ar",
                "44100",
                "-ac",
                "2",
                "-b:a",
                "128k",
                str(styled_video),
            ]
            _run_ffmpeg(cmd)
        else:
            if top_banner_text:
                _report(68, "正在叠加顶部爆款大标题")
                banner_ass = work_dir / "banner.ass"
                build_ass_subtitles(
                    banner_ass,
                    sentences=[],
                    keywords=keywords,
                    top_banner_text=top_banner_text,
                    total_duration=merged_dur,
                )
                ass_escaped = _escape_filter_path(banner_ass)
                cmd = [
                    settings.ffmpeg_path,
                    "-y",
                    "-i",
                    str(merged_raw),
                    "-vf",
                    f"ass='{ass_escaped}'",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-crf",
                    "22",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "copy",
                    str(styled_video),
                ]
                _run_ffmpeg(cmd)
            else:
                styled_video = merged_raw

        mode_tag = "解说版" if mode == "narration_mix" else "高能卡点版"
        output_filename = f"drama{drama['id']}_job{job_id}_v{variant_index}_{mode_tag}.mp4"
        final_output = settings.outputs_dir / output_filename

        if config.get("add_cta_outro", True):
            _report(88, "正在拼接片尾引导贴片 (CTA)")
            cta_text = (
                (config.get("cta_text") or "").strip()
                or (cliffhanger.get("cta_text") if cliffhanger else "")
                or drama.get("cta_text")
                or "点击左下角看全集，结局太解气！"
            )
            outro_path = _build_cta_outro(cta_text, work_dir / "cta_outro.mp4", work_dir)
            _concat_segments([styled_video, outro_path], final_output, work_dir)
        else:
            shutil.copy2(styled_video, final_output)

        _report(100, "渲染完成")
        return output_filename, final_output
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
