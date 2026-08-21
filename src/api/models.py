"""Pydantic schemas for the TTS API."""

from pydantic import BaseModel
from typing import Dict, Any, Optional


class TTSRequest(BaseModel):
    """Schema for a text-to-speech generation request."""

    text: str
    voice: str = "af_heart"
    speed: float = 1.0


