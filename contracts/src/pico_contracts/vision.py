"""Camera frames and vision-model detections (DESIGN §3, §6.3)."""

from __future__ import annotations

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from pico_contracts._base import PicoModel, Probability, VersionedModel

FramePurpose = Literal["find_scan", "find_verify", "dashboard"]
FIND_PURPOSES: frozenset[str] = frozenset({"find_scan", "find_verify"})
MAX_JPEG_B64_CHARS = 400_000  # 640 px JPEG q70 is ~50-150 KB; base64 adds a third

Unit = Annotated[float, Field(ge=0, le=1)]


class Frame(VersionedModel):
    """One camera frame. Find frames must have their faces blurred on the Pi."""

    id: UUID
    ts: AwareDatetime
    jpeg_b64: str = Field(min_length=4, max_length=MAX_JPEG_B64_CHARS)
    pan_deg: float = Field(ge=-90, le=90)
    tilt_deg: float = Field(ge=-45, le=70)
    faces_blurred: bool
    purpose: FramePurpose

    @model_validator(mode="after")
    def _find_frames_are_blurred(self) -> Self:
        if self.purpose in FIND_PURPOSES and not self.faces_blurred:
            raise ValueError("find frames must have faces blurred")
        return self


class Detection(PicoModel):
    """scene_judge's verdict for one frame."""

    frame_id: UUID
    present: bool
    confidence: Probability
    bbox: tuple[Unit, Unit, Unit, Unit] | None  # normalised x0, y0, x1, y1
    location_hint: str = Field(max_length=120)  # "on the floor left of the couch"

    @model_validator(mode="after")
    def _bbox_is_ordered(self) -> Self:
        if self.bbox is not None:
            x0, y0, x1, y1 = self.bbox
            if x0 >= x1 or y0 >= y1:
                raise ValueError("bbox must satisfy x0 < x1 and y0 < y1")
        return self


class SceneVerdict(PicoModel):
    """scene_judge output: one detection per input frame (≤ 7 frames per call)."""

    detections: list[Detection] = Field(max_length=7)
