import io
import os
import tempfile
import wave
from dataclasses import dataclass
from typing import Optional

from src.config import get_settings


@dataclass
class SpeechTranscriptionResult:
    transcript: str
    duration_sec: Optional[float]
    engine: str
    sample_rate: Optional[int] = None


def transcribe_audio_bytes(
    audio_bytes: bytes,
    filename: str,
    transcript_hint: Optional[str] = None,
) -> SpeechTranscriptionResult:
    if not audio_bytes:
        raise ValueError("Uploaded audio file is empty")

    ext = os.path.splitext(filename or "")[1].lower()
    if ext not in {".wav", ".mp3", ".ogg", ".flac", ".m4a", ".txt"}:
        raise ValueError(f"Unsupported audio format '{ext}'. Supported: .wav, .mp3, .ogg, .flac, .m4a, .txt")

    if ext == ".txt":
        decoded = audio_bytes.decode("utf-8", errors="strict").strip()
        if not decoded:
            raise ValueError("Uploaded transcript file is empty")
        return SpeechTranscriptionResult(transcript=decoded, duration_sec=None, engine="text_upload")

    duration_sec: Optional[float] = None
    sample_rate: Optional[int] = None

    if ext == ".wav":
        try:
            with wave.open(io.BytesIO(audio_bytes), "rb") as wav_file:
                frames = wav_file.getnframes()
                rate = wav_file.getframerate()
                if rate > 0:
                    duration_sec = round(frames / float(rate), 3)
                    sample_rate = rate
        except wave.Error as exc:
            raise ValueError(f"Malformed WAV audio file: {exc}") from exc

    settings = get_settings()
    if settings.enable_whisper:
        try:
            import whisper  # type: ignore

            model = whisper.load_model(settings.whisper_model_size)
            with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
                tmp.write(audio_bytes)
                tmp_path = tmp.name
            try:
                result = model.transcribe(tmp_path)
                text = (result.get("text") or "").strip()
                if text:
                    return SpeechTranscriptionResult(
                        transcript=text,
                        duration_sec=duration_sec,
                        engine=f"whisper-{settings.whisper_model_size}",
                        sample_rate=sample_rate,
                    )
            finally:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
        except ImportError:
            pass

    if transcript_hint and transcript_hint.strip():
        return SpeechTranscriptionResult(
            transcript=transcript_hint.strip(),
            duration_sec=duration_sec,
            engine="wav_metadata+transcript_hint",
            sample_rate=sample_rate,
        )

    raise ValueError(
        "Audio transcription requires either ENABLE_WHISPER=true with openai-whisper installed "
        "or a 'transcript_hint' field alongside the audio upload in offline mode."
    )
