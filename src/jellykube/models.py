from datetime import datetime
from enum import StrEnum
import json
from pathlib import Path
from typing import Self, Annotated

from pydantic import BaseModel, ConfigDict, Field, AfterValidator, PlainSerializer, model_validator
from tinytag import TinyTag, ParseError

from .config import MUSIC_FILE_EXTENSIONS


def serialize_tiny_tag(value: TinyTag) -> dict:
    return value.as_dict()


class UploadStatus(StrEnum):
    NOT_UPLOADED = "not uploaded"
    IN_PROGRESS = "in progress"
    UPLOADED = "uploaded"
    FAILED = "failed"


class UploadOptions(BaseModel):
    file_path: Annotated[Path, AfterValidator(Path.resolve)]

class UploadState(UploadOptions):
    last_updated: datetime = Field(default_factory=datetime.now)


class UploadAddCommandOptions(UploadOptions):
    pass

class UploadPushCommandOptions(BaseModel):
    force: bool

class UploadStatusCommandOptions(BaseModel):
    filter: UploadStatus | None = None
    show_as_json: bool

class SongMetadata(BaseModel):
    title: str | None = None
    artist: str | None = None
    album: str | None = None
    release_date: datetime = Field(default_factory=datetime.now)

    @classmethod
    def from_tiny_tag(cls, tag: TinyTag):

        obj = cls(
            title=tag.title,
            artist=tag.artist,
            album=tag.album,            
        )

        if tag.year:
            obj.release_date = datetime.fromisoformat(tag.year)

        return obj



class FileUpload(UploadState):
    status: UploadStatus = UploadStatus.NOT_UPLOADED
    metadata: SongMetadata = SongMetadata()

    @model_validator(mode="after")
    def set_song_metadata(self) -> Self:
        
        if not self.file_path.exists():
            raise FileNotFoundError(f"{self.file_path} cannot be found.")

        if self.file_path.suffix not in MUSIC_FILE_EXTENSIONS:
            raise ParseError(f"File is not a supported audio file type (file extension: {self.file_path.suffix}).")

        metadata = TinyTag.get(self.file_path)
        self.metadata = SongMetadata.from_tiny_tag(metadata)

        return self


class StagingArea(UploadState):
    staged_files: list[FileUpload] = []

    def ensure_state_file_exists(self) -> None:
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.file_path.exists():
            self.file_path.touch()


    def save_to_file(self) -> None:
        """
        Writes the the current instance into the state file, using 
        the file path defined in the `file_path` attribute of the object.
        """
        self.ensure_state_file_exists()
        self.last_updated = datetime.now()

        with open(self.file_path, mode="w", encoding="utf-8") as state_file:
            dump_data = self.model_dump_json(indent=4)
            state_file.write(dump_data + "\n")


    def load_from_file(self) -> None:
        """
        Reads the state file into the current instance, using the file
        defined in the `stored_at` attribute of the object. Does nothing if
        the file doesn't exist or is empty.
        """
        if not self.file_path.exists():
            return
        
        with open(self.file_path, mode="r", encoding="utf-8") as state_file:
            raw_text = state_file.read()
            if not raw_text:
                return
            
            current_state = self.model_validate_json(raw_text)
            self.last_updated = current_state.last_updated
            self.staged_files = current_state.staged_files