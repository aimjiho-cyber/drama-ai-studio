import asyncio
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass
class TimedSentence:
    text: str
    start_sec: float
    end_sec: float


def _split_sentences(script: str) -> list[str]:
    raw = re.split(r"[。！？!?；;\n]+", script.strip())
    sentences: list[str] = []
    for part in raw:
        part = part.strip(" ，,、")
        if not part:
            continue
        if len(part) <= 16:
            sentences.append(part)
        else:
            sub_parts = re.split(r"[，,、]+", part)
            buf = ""
            for sp in sub_parts:
                sp = sp.strip()
                if not sp:
                    continue
                if len(buf) + len(sp) <= 15:
                    buf = f"{buf} {sp}".strip() if buf else sp
                else:
                    if buf:
                        sentences.append(buf)
                    buf = sp
            if buf:
                sentences.append(buf)
    return sentences


async def _synthesize_async(
    text: str,
    out_audio_path: Path,
    voice: str,
    rate: str,
) -> list[TimedSentence]:
    import edge_tts

    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
    word_events: list[tuple[float, float, str]] = []

    with open(out_audio_path, "wb") as f:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start_s = chunk["offset"] / 10_000_000.0
                dur_s = chunk["duration"] / 10_000_000.0
                word_events.append((start_s, start_s + dur_s, chunk["text"]))

    sentences = _split_sentences(text)
    if not sentences:
        return []

    total_dur = word_events[-1][1] if word_events else max(4.0, len(text) * 0.18)
    total_chars = sum(len(s) for s in sentences) or 1

    timed: list[TimedSentence] = []
    cursor = 0.0
    for s in sentences:
        seg_dur = total_dur * (len(s) / total_chars)
        start_s = round(cursor, 3)
        end_s = round(min(total_dur, cursor + seg_dur), 3)
        timed.append(TimedSentence(text=s, start_sec=start_s, end_sec=max(start_s + 0.3, end_s)))
        cursor = end_s
    return timed


def synthesize_narration(
    script: str,
    out_audio_path: Path,
    *,
    voice: str = "zh-CN-YunxiNeural",
    rate: str = "+12%",
) -> list[TimedSentence]:
    if not script.strip():
        raise ValueError("解说词为空，无法生成配音。")
    out_audio_path.parent.mkdir(parents=True, exist_ok=True)
    return asyncio.run(_synthesize_async(script.strip(), out_audio_path, voice, rate))
