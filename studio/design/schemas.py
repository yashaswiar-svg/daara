"""Validated request schemas for the Phase 9 creative workspace."""

import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

ID_PATTERN = r"^[a-f0-9]{32}$"
STATUS = Literal["draft", "approved", "rejected"]
TOOL = Literal[
    "rectangle", "brush", "lasso", "eraser", "invert", "clear",
    "component", "undo", "redo",
]
COMPONENT = Literal[
    "saree", "border", "pallu", "body", "embroidery", "zari", "blouse", "background", "full",
]
OPERATION = Literal["recolour", "brightness", "contrast", "saturate", "sharpen", "blur"]
JOB_PRESET = Literal[
    "zari-highlight", "pallu-repeat", "motif-scatter", "fabric-reweave", "palette-transfer"
]
MAX_ENCODED_IMAGE = 14 * 1024 * 1024


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NewProject(Strict):
    origin_photo_id: str = Field(min_length=32, max_length=32, pattern=ID_PATTERN)
    name: str | None = Field(default=None, max_length=96)


class PatchProject(Strict):
    name: str | None = Field(default=None, min_length=1, max_length=96)
    favourite: StrictBool | None = None

    @model_validator(mode="after")
    def some_change(self):
        if self.name is None and self.favourite is None:
            raise ValueError("Provide a name or favourite flag.")
        return self


class NewVersion(Strict):
    parent_version_id: str = Field(min_length=32, max_length=32, pattern=ID_PATTERN)
    label: str = Field(min_length=1, max_length=96)
    image_base64: str | None = None
    copy_from_version_id: str | None = Field(
        default=None, min_length=32, max_length=32, pattern=ID_PATTERN
    )
    mask_base64: str | None = None
    user_prompt: str | None = Field(default=None, max_length=1000)
    selected_region: dict[str, Any] | None = None
    editing_params: dict[str, Any] | None = None
    ai_model: str = Field(default="offline-copy", min_length=1, max_length=64)
    approval_status: STATUS = "draft"

    @model_validator(mode="after")
    def check_source(self):
        if bool(self.image_base64) == bool(self.copy_from_version_id):
            raise ValueError("Provide either image_base64 or copy_from_version_id.")
        if self.image_base64 and len(self.image_base64) > MAX_ENCODED_IMAGE:
            raise ValueError("Use the multipart upload for images over 10 MB.")
        for field in (self.selected_region, self.editing_params):
            if field is not None and len(json.dumps(field)) > 4096:
                raise ValueError("Editing metadata is too large.")
        self.label = self.label.strip()
        if not self.label:
            raise ValueError("Give this version a name.")
        return self


class PatchVersion(Strict):
    label: str | None = Field(default=None, min_length=1, max_length=96)
    favourite: StrictBool | None = None
    approval_status: STATUS | None = None

    @model_validator(mode="after")
    def some_change(self):
        if self.label is None and self.favourite is None and self.approval_status is None:
            raise ValueError("Provide a label, favourite flag or approval status.")
        return self


class Confirm(Strict):
    confirm: StrictBool = False


def _size(value, name):
    if value is not None and len(json.dumps(value)) > 4096:
        raise ValueError(f"{name} is too large.")
    return value


class Selection(Strict):
    version_id: str = Field(min_length=32, max_length=32, pattern=ID_PATTERN)
    tool: TOOL
    geometry: dict[str, Any] | None = None
    feather: float = Field(default=0, ge=0, le=25)

    @model_validator(mode="after")
    def check_tool(self):
        self.geometry = _size(self.geometry, "geometry")
        if self.tool in {"rectangle", "brush", "lasso", "eraser", "component"} and not self.geometry:
            raise ValueError("Provide geometry for this selection tool.")
        if self.tool == "component" and self.geometry.get("component") not in COMPONENT.__args__:
            raise ValueError("Choose a supported saree component.")
        if self.tool in {"undo", "redo", "invert", "clear"} and self.geometry:
            raise ValueError("This tool does not take geometry.")
        return self


class Preview(Strict):
    version_id: str = Field(min_length=32, max_length=32, pattern=ID_PATTERN)
    operation: OPERATION
    params: dict[str, Any] | None = None
    feather: float = Field(default=0, ge=0, le=25)
    mask_base64: str | None = None

    @model_validator(mode="after")
    def check_size(self):
        self.params = _size(self.params, "params")
        if self.mask_base64 and len(self.mask_base64) > MAX_ENCODED_IMAGE:
            raise ValueError("Mask image is too large.")
        return self


class SavePreview(Strict):
    parent_version_id: str = Field(min_length=32, max_length=32, pattern=ID_PATTERN)
    label: str = Field(min_length=1, max_length=96)
    image_base64: str = Field(min_length=1)
    mask_base64: str = Field(min_length=1)
    editing_params: dict[str, Any] | None = None
    selected_region: dict[str, Any] | None = None

    @model_validator(mode="after")
    def check_size(self):
        if len(self.image_base64) > MAX_ENCODED_IMAGE or len(self.mask_base64) > MAX_ENCODED_IMAGE:
            raise ValueError("Use the multipart upload for images over 10 MB.")
        self.editing_params = _size(self.editing_params, "editing_params")
        self.selected_region = _size(self.selected_region, "selected_region")
        self.label = self.label.strip()
        if not self.label:
            raise ValueError("Give this version a name.")
        return self


class NewJob(Strict):
    project_id: str = Field(min_length=32, max_length=32, pattern=ID_PATTERN)
    parent_version_id: str = Field(min_length=32, max_length=32, pattern=ID_PATTERN)
    model_id: str = Field(default="offline-generative", min_length=1, max_length=64)
    preset: JOB_PRESET
    params: dict[str, Any] | None = None

    @model_validator(mode="after")
    def check_size(self):
        self.params = _size(self.params, "params")
        return self
