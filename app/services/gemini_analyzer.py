import os
import subprocess
import time
from pathlib import Path
from typing import Any

from app.config import settings
from app.schemas import CliffhangerClip, DramaAnalysisPlan, HookClip, MainClip


ANALYZE_PROMPT = """你是一位资深的国内抖音/快手短剧投流爆款剪辑导演。
请观看上传的短剧分集视频（按顺序对应分集编号），为这部短剧策划一套高转化率的投流二创剪辑方案。

要求如下：
1. hooks（2~4个黄金前3秒倒叙Hook）：
   - 从高潮冲突最炸裂的瞬间挑选（例如：身份反转、扇耳光、当众羞辱、下跪求饶、豪门亮身份）。
   - 每段时长严格控制在 2.5~4.0 秒之间。
   - top_title 必须是极具网感的抖音顶部爆款标题（10~18个字，制造强烈反差或悬念）。
2. main_clips（3~6段高密度主线片段）：
   - 按剧情推进顺序挑选最紧凑、冲突最密集的片段，剔除慢节奏空镜和无效过场。
   - 总时长控制在 45~90 秒左右，让观众一口气看上头。
3. cliffhanger（1个断崖卡点结尾）：
   - 选在“刚要打脸/刚要揭晓真相/情绪拉到最高点”的瞬间戛然而止（时长 2~4 秒）。
   - cta_text 写一句强引导点击左下角看全集的短文案（12~22字）。
4. narration_script（爽剧解说混剪口播稿）：
   - 140~220 字，用国内爆款短剧解说口吻（短句、强冲突、高节奏、多反问和悬念感，结尾留钩子引导看全集）。
5. highlight_keywords（5~10个高亮词）：
   - 从解说词中提取适合在字幕里标金黄色高亮的强情绪词（如：千亿、离婚、亲妈、下跪、打脸）。

请严格遵守视频真实时长，所有 start_sec 和 end_sec 单位均为秒，且必须小于对应分集的实际时长。"""


def _build_proxy_video(src_path: Path, drama_id: int, episode_no: int) -> Path:
    proxy_path = settings.proxies_dir / f"drama_{drama_id}_ep_{episode_no}_proxy.mp4"
    if proxy_path.exists() and proxy_path.stat().st_size > 0:
        return proxy_path

    cmd = [
        settings.ffmpeg_path,
        "-y",
        "-i",
        str(src_path),
        "-vf",
        "scale=-2:480,fps=4",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-crf",
        "32",
        "-c:a",
        "aac",
        "-b:a",
        "48k",
        str(proxy_path),
    ]
    try:
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return proxy_path
    except Exception:
        return src_path


def _configure_proxy_env() -> None:
    if settings.http_proxy:
        os.environ["HTTP_PROXY"] = settings.http_proxy
    if settings.https_proxy:
        os.environ["HTTPS_PROXY"] = settings.https_proxy


def build_demo_plan(drama: dict[str, Any], episodes: list[dict[str, Any]]) -> DramaAnalysisPlan:
    first_ep = episodes[0] if episodes else {"episode_no": 1, "duration_sec": 60.0}
    last_ep = episodes[-1] if episodes else first_ep

    def _safe_span(dur: float, start_ratio: float, length: float) -> tuple[float, float]:
        effective_dur = dur if dur > 6 else 60.0
        start = round(max(0.0, min(effective_dur - length - 0.5, effective_dur * start_ratio)), 2)
        end = round(min(effective_dur - 0.2, start + length), 2)
        if end <= start:
            start, end = 0.0, min(effective_dur, max(3.0, length))
        return start, end

    h1_s, h1_e = _safe_span(last_ep.get("duration_sec", 60.0), 0.55, 3.2)
    h2_s, h2_e = _safe_span(first_ep.get("duration_sec", 60.0), 0.35, 3.0)
    m1_s, m1_e = _safe_span(first_ep.get("duration_sec", 60.0), 0.05, 16.0)
    m2_s, m2_e = _safe_span(last_ep.get("duration_sec", 60.0), 0.25, 18.0)
    c_s, c_e = _safe_span(last_ep.get("duration_sec", 60.0), 0.78, 3.0)

    title = drama.get("title", "爆款短剧")
    return DramaAnalysisPlan(
        hooks=[
            HookClip(
                episode_no=last_ep["episode_no"],
                start_sec=h1_s,
                end_sec=h1_e,
                top_title="全场嘲笑她穷酸，下一秒身份曝光惊呆众人！",
                reason="强身份反差 + 情绪爆发前3秒抓眼球",
            ),
            HookClip(
                episode_no=first_ep["episode_no"],
                start_sec=h2_s,
                end_sec=h2_e,
                top_title=f"《{title}》刚签完离婚协议，千亿豪门找上门！",
                reason="强悬念反转适合测高点击率",
            ),
        ],
        main_clips=[
            MainClip(
                episode_no=first_ep["episode_no"],
                start_sec=m1_s,
                end_sec=m1_e,
                summary="开局矛盾激化，反派当众羞辱主角",
            ),
            MainClip(
                episode_no=last_ep["episode_no"],
                start_sec=m2_s,
                end_sec=m2_e,
                summary="主角反击铺垫，关键人物登场",
            ),
        ],
        cliffhanger=CliffhangerClip(
            episode_no=last_ep["episode_no"],
            start_sec=c_s,
            end_sec=c_e,
            cta_text=drama.get("cta_text") or "下一秒全场下跪！点击左下角看全集",
        ),
        narration_script=(
            f"谁能想到，被当众羞辱的普通人，背后竟然藏着惊天身份！"
            f"在《{title}》里，所有人都以为她无依无靠，可就在反派最嚣张的那一刻，"
            f"一通神秘电话直接震动全场！下一秒推门而入的究竟是谁？"
            f"想知道结局有多解气，赶紧点击左下角看完整大结局！"
        ),
        highlight_keywords=["惊天身份", "当众羞辱", "嚣张", "神秘电话", "完整大结局", "左下角"],
    )


def analyze_drama_with_gemini(
    drama: dict[str, Any],
    episodes: list[dict[str, Any]],
    *,
    use_demo_fallback: bool = False,
    custom_instruction: str = "",
) -> tuple[DramaAnalysisPlan, str]:
    if not episodes:
        raise ValueError("该剧目还没有上传任何分集视频，请先上传至少 1 集视频。")

    api_key = settings.gemini_api_key.strip()
    if not api_key or api_key == "your_gemini_api_key_here":
        if use_demo_fallback:
            return build_demo_plan(drama, episodes), "demo"
        raise RuntimeError(
            "未配置 GEMINI_API_KEY。请在 .env 中填入有效 Key，或勾选「使用演示拆剧方案」体验流程。"
        )

    _configure_proxy_env()
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    uploaded_files = []
    contents: list[Any] = []

    try:
        ep_meta_lines = []
        target_eps = episodes[:5]
        for ep in target_eps:
            src = Path(ep["file_path"])
            if not src.exists():
                raise FileNotFoundError(f"分集文件不存在: {src}")
            proxy = _build_proxy_video(src, drama["id"], ep["episode_no"])
            uploaded = client.files.upload(file=str(proxy))
            while uploaded.state.name == "PROCESSING":
                time.sleep(2)
                uploaded = client.files.get(name=uploaded.name)
            if uploaded.state.name != "ACTIVE":
                raise RuntimeError(f"Gemini 文件处理失败: {uploaded.state.name}")
            uploaded_files.append(uploaded)
            contents.append(uploaded)
            ep_meta_lines.append(
                f"- 第 {ep['episode_no']} 集（时长约 {ep.get('duration_sec', 0):.1f} 秒）"
            )

        prompt = (
            f"{ANALYZE_PROMPT}\n\n"
            f"【剧目信息】\n"
            f"剧名：{drama.get('title', '')}\n"
            f"题材：{drama.get('genre', '')}\n"
            f"简介：{drama.get('description', '')}\n"
            f"默认引导文案：{drama.get('cta_text', '')}\n"
            f"已上传分集：\n" + "\n".join(ep_meta_lines)
        )
        if custom_instruction.strip():
            prompt += f"\n\n【运营额外要求】\n{custom_instruction.strip()}"

        contents.append(prompt)

        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=contents,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=DramaAnalysisPlan,
                temperature=0.4,
            ),
        )
        plan = DramaAnalysisPlan.model_validate_json(response.text)
        return plan, "gemini"
    finally:
        for uf in uploaded_files:
            try:
                client.files.delete(name=uf.name)
            except Exception:
                pass
