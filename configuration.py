import argparse
import re
import shlex
import subprocess
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(
        description="Set a fixed ImageProcessing route or restore saved settings."
    )
    parser.add_argument("host", metavar="user@host", help="SSH destination")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--route", metavar="0AAAAA", help="0 = GCP, A = offload host")
    action.add_argument("--reset", action="store_true", help="Restore saved settings")
    if len(sys.argv) == 1:
        parser.print_help()
        return 0
    args = parser.parse_args()
    if not args.host or args.host.startswith("-"):
        parser.error("Expected an SSH destination such as user@host.")
    if args.route is not None and not re.fullmatch(r"0[0A]{5}", args.route):
        parser.error("Expected six characters: GetInput=0, then five workers using 0 or A.")

    helper = Path(__file__).resolve().with_name("configuration_remote.py")
    arguments = ("reset", "") if args.reset else ("route", args.route)
    command = f'cd "$HOME/unfaasener" && venv/bin/python - {shlex.join(arguments)}'
    try:
        subprocess.run(["ssh", args.host, command], input=helper.read_bytes(), check=True)
    except subprocess.CalledProcessError as error:
        return error.returncode if error.returncode > 0 else 128 - error.returncode
    except OSError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
