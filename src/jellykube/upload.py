from argparse import Namespace
import json
import logging
import os
from pathlib import Path

import jellyfin
from jellyfin.items import Item, ItemCollection
from rich import print

from .models import UploadAddCommandOptions, UploadPushCommandOptions, UploadStatusCommandOptions, StagingArea, UploadStatus, FileUpload
from .config import Config, MUSIC_FILE_EXTENSIONS, STATE_FILE_PATH

logger = logging.getLogger(__name__)


def raise_on_not_found(path: Path) -> None:
    if not path.exists():
        raise FileNotFoundError(f"File at '{path.absolute()}' cannot be found.")


def exists_on_jellyfin(upload: FileUpload) -> bool:
    return False


def stage_file(cli_args: Namespace, cfg: Config) -> None:
    """
    Adds file to the staging area, recursively if path given is to a folder.
    """

    args = UploadAddCommandOptions.model_validate(cli_args, from_attributes=True)

    state = StagingArea(file_path=STATE_FILE_PATH)
    state.load_from_file()

    file_path = args.file_path
    file_uploads = []

    if file_path.is_dir():
        file_upload_paths = []
        audio_globs = [f"*{ext}" for ext in MUSIC_FILE_EXTENSIONS]

        for glob in audio_globs:
            glob_res = file_path.rglob(glob)
            file_upload_paths.extend(glob_res)

        file_uploads = [FileUpload(file_path=f) for f in file_upload_paths]

    else:
        file_uploads = [FileUpload(file_path=args.file_path)]
    
    state.staged_files.extend(file_uploads)
    state.save_to_file()


def unstage_file(cli_args: Namespace, cfg: Config) -> None:
    """
    Removes a file to the staging area, recursively if path is to a folder.
    """

    args = UploadAddCommandOptions.model_validate(cli_args, from_attributes=True)

    state = StagingArea(file_path=STATE_FILE_PATH)
    state.load_from_file()

    file_path = args.file_path

    file_glob = file_path / "*" if file_path.is_dir() else file_path
    files_after_drop = [f for f in state.staged_files if not f.file_path.match(str(file_glob))]

    if len(files_after_drop) == len(state.staged_files):
        logger.error("No staged files matched the file path given.")
        return
    
    state.staged_files = files_after_drop
    state.save_to_file()


def color_status(s: UploadStatus, max_status_width: int) -> str:
    match s:
        case UploadStatus.NOT_UPLOADED:
            return f"[blue]{s.ljust(max_status_width)}[/blue]"
        case UploadStatus.IN_PROGRESS:
            return f"[yellow]{s.ljust(max_status_width)}[/yellow]"
        case UploadStatus.UPLOADED:
            return f"[green]{s.ljust(max_status_width)}[/green]"        
        case UploadStatus.FAILED:
            return f"[red]{s.ljust(max_status_width)}[/red]"
        case _:
            return s


def show_status(cli_args: Namespace, cfg: Config) -> None:
    args = UploadStatusCommandOptions.model_validate(cli_args, from_attributes=True)

    state = StagingArea(file_path=STATE_FILE_PATH)
    state.load_from_file()

    file_statuses = state.staged_files
    if args.filter:
        file_statuses = [f for f in state.staged_files if f.status == args.filter]

    status_width = 12
    printout_lines = [f"\n[bold]{'Status'.ljust(status_width)}[/bold] | [bold]File path[/bold]"]
    printout_lines.extend([f"{color_status(f.status, status_width)} | [purple]{f.file_path}[/purple]" for f in file_statuses])
    printout = "\n".join(printout_lines) + "\n"

    if args.show_as_json:
        logger.warning("JSON printing is not yet supported.")

    print(printout)


def is_same_song(upload: FileUpload, item: Item) -> bool:
    """
    Compares songs based on title, artist(s), and album.
    For artists, the string is assumed to be unparsed: 
    "Kaskade & Deadmau5" is regarded as a single artist
    (the artist delimiter on Jellyfin is a comma, not
    an ampersand, so Jellyfin sees this as a single 
    artist).
    """
    return upload.metadata.title == item.name \
        and upload.metadata.artist == item.artists[0] \
        and upload.metadata.album == item.album


def unstage_existing_songs(state: StagingArea, cfg: Config) -> list[FileUpload]:
    """
    Finds staged songs on the Jellyfin server, and unstages 
    them from the staging file.
    """
    logger.info("Checking staged files against server library...")
    api = jellyfin.api(cfg.jellyfin_url, cfg.api_key)
    api.user = cfg.jellyfin_user

    song_info = [(f.metadata.title, f.metadata.artist, f.metadata.album) for f in state.staged_files]
    titles, artists, albums = map(list, zip(*song_info))  # transpose the list of tuples into a group of lists

    search = api.items.search
    search.is_movie = False
    search.artists = artists
    search.albums = albums
    search_results: ItemCollection = search.recursive().all   # unable to filter by multiple titles

    staged = state.staged_files

    if len(search_results) == 0:
        return staged
    
    for upload in state.staged_files:
        for sr in search_results:
            if is_same_song(upload, sr):
                logger.warning(
                    f"'{upload.metadata.title}' " +
                    f"by {upload.metadata.artist} " +
                    f"(on album {upload.metadata.album}) " +
                    "already exists on the server, unstaging the file."
                )
                staged.remove(upload)

    return staged


def push_to_jellyfin(cli_args: Namespace, cfg: Config) -> None:
    """
    Completes the upload of staged files to Jellyfin, checking the songs with the same 
    title, artist, and album year on the server.
    """
    args = UploadPushCommandOptions.model_validate(cli_args, from_attributes=True)

    state = StagingArea(file_path=STATE_FILE_PATH)
    state.load_from_file()

    if len(state.staged_files) == 0:
        logger.info("Nothing staged for upload.")
        return

    if not args.force:
        state.staged_files = unstage_existing_songs(state, cfg)

    songs = "\n - ".join([f.metadata.title or "" for f in state.staged_files])
    logger.info(f"I would push these songs if i were working: {songs or '(none)'}")

    state.save_to_file()
    