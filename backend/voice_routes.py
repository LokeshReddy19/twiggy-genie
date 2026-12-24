import os

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from groq import AsyncGroq, APIError, BadRequestError, RateLimitError

from chat_routes import get_authenticated_identity

router = APIRouter(prefix="/api/voice", tags=["Voice"])
MAX_AUDIO_SIZE = 5 * 1024 * 1024
ALLOWED_AUDIO_TYPES = {
    "audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "m4a",
    "audio/wav": "wav", "audio/mpeg": "mp3",
}


@router.post("/transcribe")
async def transcribe(file: UploadFile, identity=Depends(get_authenticated_identity)):
    mime = (file.content_type or "").split(";")[0].strip().lower()
    if mime not in ALLOWED_AUDIO_TYPES:
        raise HTTPException(415, "Unsupported audio format")
    audio = await file.read(MAX_AUDIO_SIZE + 1)
    if not audio:
        raise HTTPException(400, "Empty recording")
    if len(audio) > MAX_AUDIO_SIZE:
        raise HTTPException(413, "Recordings must be at most 5 MiB")
    key = os.getenv("GROQ_API_KEY")
    if not key:
        raise HTTPException(503, "Voice transcription is not configured")
    try:
        async with AsyncGroq(api_key=key, timeout=45, max_retries=0) as client:
            result = await client.audio.transcriptions.create(
                file=("recording." + ALLOWED_AUDIO_TYPES[mime], audio, mime),
                model=os.getenv("GROQ_STT_MODEL", "whisper-large-v3-turbo"),
                temperature=0,
            )
    except BadRequestError as exc:
        raise HTTPException(400, "Could not read this recording") from exc
    except RateLimitError as exc:
        raise HTTPException(429, "Voice quota reached. Please type your message.") from exc
    except APIError as exc:
        raise HTTPException(502, "Voice transcription unavailable") from exc
    text = (result.text or "").strip()
    if not text:
        raise HTTPException(422, "No speech detected. Please try again.")
    return {"text": text}
