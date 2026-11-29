"""Bilingual Patient Settlement Audio Summary using Gemini 3.8 Flash Lite TTS."""

from __future__ import annotations

import io
import wave
from typing import Literal

from google.genai import types

from backend.config import MODEL_IDS, call_with_retry, get_beta_client


def _pcm16_to_wav(pcm_bytes: bytes, sample_rate: int = 24000, channels: int = 1) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)  # 16-bit signed PCM
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def synthesize_patient_summary_audio(
    text: str,
    language: Literal["en", "hi"] = "en",
) -> tuple[bytes, str]:
    """Generate empathetic spoken audio for the patient discharge counter summary.

    Returns `(audio_bytes, media_type)`.
    """
    cleaned = (text or "").strip()
    if not cleaned:
        raise ValueError("Summary text is empty.")

    client = get_beta_client()
    voice_name = "Kore" if language == "en" else "Aoede"
    prompt = (
        "Read the following hospital cashless settlement explanation aloud in a calm, "
        "warm, reassuring tone for a patient's family:\n\n"
        f"{cleaned}"
    )

    response = call_with_retry(
        lambda: client.models.generate_content(
            model=MODEL_IDS["tts_fast"],
            contents=prompt,
            config=types.GenerateContentConfig(
                response_modalities=["AUDIO"],
                speech_config=types.SpeechConfig(
                    voice_config=types.VoiceConfig(
                        prebuilt_voice_config=types.PrebuiltVoiceConfig(
                            voice_name=voice_name,
                        )
                    )
                ),
            ),
        )
    )

    for cand in response.candidates or []:
        if not cand.content:
            continue
        for part in cand.content.parts or []:
            inline = getattr(part, "inline_data", None)
            if inline and inline.data:
                mime = (inline.mime_type or "audio/L16;rate=24000").lower()
                raw = inline.data
                if "wav" in mime or "mpeg" in mime or "mp3" in mime or "ogg" in mime:
                    return raw, mime.split(";")[0]
                # Parse sample rate if present (e.g. audio/L16;codec=pcm;rate=24000)
                rate = 24000
                for seg in mime.split(";"):
                    if seg.strip().startswith("rate="):
                        try:
                            rate = int(seg.strip().split("=", 1)[1])
                        except ValueError:
                            pass
                return _pcm16_to_wav(raw, sample_rate=rate), "audio/wav"

    raise RuntimeError("Gemini TTS returned no audio data.")
