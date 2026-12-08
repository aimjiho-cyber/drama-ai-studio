from pathlib import Path
from typing import Iterable

from app.services.tts_service import TimedSentence


def _fmt_ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    if cs >= 100:
        cs = 99
    return f"{hrs}:{mins:02d}:{secs:02d}.{cs:02d}"


def _escape_ass(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def _highlight_keywords(text: str, keywords: Iterable[str]) -> str:
    escaped = _escape_ass(text)
    for kw in sorted(set(k.strip() for k in keywords if k.strip()), key=len, reverse=True):
        safe_kw = _escape_ass(kw)
        if safe_kw in escaped:
            escaped = escaped.replace(
                safe_kw,
                r"{\c&H00D7FF&\b1}" + safe_kw + r"{\c&HFFFFFF&\b1}",
            )
    return escaped


def build_ass_subtitles(
    out_ass_path: Path,
    *,
    sentences: list[TimedSentence],
    keywords: list[str],
    top_banner_text: str = "",
    total_duration: float = 60.0,
) -> Path:
    header = """[Script Info]
Title: Drama AI Studio Subtitles
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 1
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: MainSub,Microsoft YaHei,66,&H00FFFFFF,&H0000D7FF,&H00000000,&H80000000,-1,0,0,0,100,100,2,0,1,5,3,2,80,150,430,1
Style: TopBanner,Microsoft YaHei,74,&H0000D7FF,&H00FFFFFF,&H00000000,&HB0000000,-1,0,0,0,100,100,3,0,1,6,3,8,70,70,170,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]

    if top_banner_text.strip():
        banner_escaped = _escape_ass(top_banner_text.strip())
        if len(banner_escaped) > 12 and "\\N" not in banner_escaped:
            mid = len(banner_escaped) // 2
            banner_escaped = banner_escaped[:mid] + "\\N" + banner_escaped[mid:]
        lines.append(
            f"Dialogue: 1,0:00:00.00,{_fmt_ass_time(total_duration)},TopBanner,,0,0,0,,{banner_escaped}\n"
        )

    for s in sentences:
        styled = _highlight_keywords(s.text, keywords)
        lines.append(
            f"Dialogue: 0,{_fmt_ass_time(s.start_sec)},{_fmt_ass_time(s.end_sec)},MainSub,,0,0,0,,{styled}\n"
        )

    out_ass_path.parent.mkdir(parents=True, exist_ok=True)
    out_ass_path.write_text("".join(lines), encoding="utf-8")
    return out_ass_path
