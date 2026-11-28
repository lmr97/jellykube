from enum import StrEnum
from importlib import metadata
from pathlib import Path
import sys
import logging
from logging import Formatter, StreamHandler
from argparse import ArgumentParser, Namespace

from rich import print
from rich.logging import RichHandler

from .config import Config
from .upload import stage_file, unstage_file, show_status, push_to_jellyfin
from .models import UploadStatus

class PathDisplayOption(StrEnum):
    ABSOLUTE = "absolute"
    RELATIVE = "relative"

def parse_cli_args(args: list[str]) -> Namespace:

    root_parser = ArgumentParser(
        prog="jellykube",
        description="For simplifying operations for Kuebrnetes-based Jellyfin instances."
    )

    root_parser.add_argument("--verbose", action="store_true", help="Show more details about the work being done.")
    # root_parser.add_argument(
    #     "--version", 
    #     action="version", 
    #     version=metadata.version(__package__ or "jellykube"), 
    #     help="Show version and exit."
    # )

    # upload
    root_subcoms = root_parser.add_subparsers()
    upload = root_subcoms.add_parser(name="upload", help="Upload files to server, using a flow similar to git.")

    # upload add
    upload_subcoms = upload.add_subparsers()
    upload_add = upload_subcoms.add_parser("add", aliases=["stage"], help="Add file to staging area, from which they are uploaded. Ignores non-audio files.")
    upload_add.add_argument("file_path", type=Path, help="The file or directory to be uploaded.")
    upload_add.set_defaults(func=stage_file)

    # upload drop
    upload_drop = upload_subcoms.add_parser("drop", aliases=["rm"], help="Take a file out of staging area.")
    upload_drop.add_argument("file_path", type=Path, help="The file or directory to be unstaged.")
    upload_drop.set_defaults(func=unstage_file)

    # upload status
    upload_status = upload_subcoms.add_parser("status", help="Show the upload status of staged files.")
    # upload_status.add_argument("filepath", type=Path, default=Path.cwd())
    # upload_status.add_argument("--recursive", "-r", action="store_true", help="Show status for all files in directory recursively.")
    upload_status.add_argument(
        "--filter", "-f", 
        metavar="STATUS", 
        choices=list(UploadStatus), 
        help="Show only staged files with the given status"
    )
    upload_status.add_argument("--json", "-j", dest="show_as_json", action="store_true", help="Display output in JSON.")
    upload_status.set_defaults(func=show_status)
    
    # upload push
    upload_push = upload_subcoms.add_parser("push", help="Complete the upload of files to the server. Duplicates are ignored.")
    upload_push.add_argument("--force", action="store_true", help="Upload to Jellyfin, don't perform duplication checks")
    upload_push.set_defaults(func=push_to_jellyfin)

    # config
    config_subcoms = root_subcoms.add_parser(name="config", help="Configuration options for the server and this console app.")
    config = config_subcoms.add_subparsers()
    
    # config server
    config_server = config.add_parser("server", help="Configuration options for the Jellyfin server.")

    # config this
    config_this = config.add_parser("this", aliases=["self"], help="Configuration options for the this console app.")

    return root_parser.parse_args(args)


def main():
    config = Config()
    cli_args = parse_cli_args(sys.argv[1:])
    
    logging.basicConfig(
        format="%(message)s", 
        handlers=[RichHandler(show_time=False, show_path=False)], 
        level=logging.INFO
    )
    logger = logging.getLogger("rich")   # for colorful logging
    
    try:
        cli_args.func(cli_args, config)
    except FileNotFoundError as fnfe:
        logger.error(fnfe)
        sys.exit(fnfe.errno)
    except Exception as e:
        logger.error(e)
        sys.exit(1)



if __name__ == "__main__":
    main()
