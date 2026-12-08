from typing import Literal, Optional
from pydantic import BaseModel, Field


class DramaCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    genre: str = Field(default="都市逆袭", max_length=60)
    description: str = Field(default="", max_length=500)
    cta_text: str = Field(
        default="点击左下角看全集，结局太解气！",
        max_length=120,
    )


class HookClip(BaseModel):
    episode_no: int = Field(..., ge=1)
    start_sec: float = Field(..., ge=0)
    end_sec: float = Field(..., gt=0)
    top_title: str = Field(..., min_length=1, max_length=60)
    reason: str = Field(default="")


class MainClip(BaseModel):
    episode_no: int = Field(..., ge=1)
    start_sec: float = Field(..., ge=0)
    end_sec: float = Field(..., gt=0)
    summary: str = Field(default="")


class CliffhangerClip(BaseModel):
    episode_no: int = Field(..., ge=1)
    start_sec: float = Field(..., ge=0)
    end_sec: float = Field(..., gt=0)
    cta_text: str = Field(default="下一秒全场傻眼！点击左下角看全集")


class DramaAnalysisPlan(BaseModel):
    """Gemini 拆剧输出的结构化方案（支持人工微调后重复批量剪辑）"""

    hooks: list[HookClip] = Field(default_factory=list)
    main_clips: list[MainClip] = Field(default_factory=list)
    cliffhanger: Optional[CliffhangerClip] = None
    narration_script: str = Field(
        default="",
        description="爽剧解说混剪模式的口播解说词（120-240字，短句强节奏）",
    )
    highlight_keywords: list[str] = Field(
        default_factory=list,
        description="字幕中需要金黄色高亮的关键词（如 总裁、离婚、千亿、下跪）",
    )


class AnalyzeRequest(BaseModel):
    use_demo_fallback: bool = Field(
        default=False,
        description="当未配置 GEMINI_API_KEY 时，是否允许生成演示拆剧方案用于测试流程",
    )
    custom_instruction: str = Field(
        default="",
        max_length=500,
        description="额外拆剧要求（例如：重点突出女主打脸反派、偏虐恋情感等）",
    )


class BatchRenderRequest(BaseModel):
    drama_id: int
    mode: Literal["plot_highlight", "narration_mix"] = Field(
        default="plot_highlight",
        description="plot_highlight=纯剧情高能卡点版；narration_mix=爽剧解说混剪版",
    )
    variant_count: int = Field(default=3, ge=1, le=30)
    enable_dedup: bool = Field(
        default=True,
        description="开启国内平台去重（随机微变速、微缩放、轻度调色、标题栏变体）",
    )
    show_top_banner: bool = Field(default=True, description="顶部叠加爆款大字标题栏")
    add_cta_outro: bool = Field(default=True, description="结尾拼接 2 秒引导贴片")
    cta_text: str = Field(default="", max_length=100)
    tts_voice: str = Field(
        default="zh-CN-YunxiNeural",
        description="解说模式配音音色（Edge-TTS 中文音色）",
    )
    tts_rate: str = Field(default="+12%", description="解说语速（国内爽剧常用 +10%~+18%）")
    original_audio_volume: float = Field(
        default=0.18,
        ge=0.0,
        le=1.0,
        description="解说模式下保留原声的音量比例",
    )
