"""Secure Me alarm system modules."""

from __future__ import annotations

# VERSION = "3.1.8"
from .base import AlarmModule
from .camera import CameraModule
from .lights import LightsModule
from .lock import LockModule
from .siren import SirenModule
from .tts import TTSModule

__all__ = [
    "AlarmModule",
    "CameraModule",
    "LightsModule",
    "LockModule",
    "SirenModule",
    "TTSModule",
]
