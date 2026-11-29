"""Voice note upload -> 16 kHz mono WAV (Umer's normalizer behind HTTP). Week 1 integration glue."""

import re
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse

from backend.audio.normalize import AudioError, UnsupportedFormat, normalize_bytes
from backend.core.config import Settings, get_settings

router = APIRouter(prefix="/api/audio", tags=["audio"])
SettingsDep = Annotated[Settings, Depends(get_settings)]
AUDIO_ID = re.compile(r"^upload-[0-9a-f]{12}$")


@router.post("/normalize")
async def normalize_upload(file: UploadFile, settings: SettingsDep) -> dict:
    limit = settings.max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"voice note is bigger than {settings.max_upload_mb} MB")
    try:
        # ffmpeg is a blocking subprocess: keep it off the event loop
        result = await run_in_threadpool(
            normalize_bytes, data, file.filename or "upload", settings.data_dir / "audio"
        )
    except UnsupportedFormat as e:
        raise HTTPException(415, str(e)) from e
    except AudioError as e:
        raise HTTPException(422, str(e)) from e

    audio_id = result.path.name.removesuffix(".16k.wav")
    return {
        "id": audio_id,
        "duration_s": round(result.duration_s, 3),
        "sample_rate": 16_000,
        "channels": 1,
        "source": {
            "codec": result.source.codec,
            "sample_rate": result.source.sample_rate,
            "channels": result.source.channels,
        },
        "wav_url": f"/api/audio/{audio_id}.wav",
    }


@router.get("/{audio_id}.wav")
def download(audio_id: str, settings: SettingsDep) -> FileResponse:
    if not AUDIO_ID.fullmatch(audio_id):  # also blocks ../ path tricks
        raise HTTPException(404, "unknown audio id")
    path = settings.data_dir / "audio" / f"{audio_id}.16k.wav"
    if not path.is_file():
        raise HTTPException(404, "unknown audio id")
    return FileResponse(path, media_type="audio/wav")
