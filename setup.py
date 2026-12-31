"""Generate private local Docker credentials or add the provider encryption key."""

import argparse
import os
import secrets
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument(
    "--provider-key",
    action="store_true",
    help="Add a missing provider encryption key to an existing installation",
)
args = parser.parse_args()
keys = ["PROVIDER_ENCRYPTION_KEY"]
flags = os.O_WRONLY
if args.provider_key:
    if any(
        line.startswith("PROVIDER_ENCRYPTION_KEY=")
        for line in Path(".env").read_text().splitlines()
    ):
        raise SystemExit(
            "Provider key already configured. Existing keys were preserved."
        )
    flags |= os.O_APPEND
else:
    flags |= os.O_CREAT | os.O_EXCL
    keys += ["POSTGRES_PASSWORD", "APP_PASSWORD", "REDIS_PASSWORD"]
with open(os.open(".env", flags, 0o600), "w") as file:
    if args.provider_key:
        print(file=file)
    for key in keys:
        print(key + "=" + secrets.token_hex(32), file=file)
