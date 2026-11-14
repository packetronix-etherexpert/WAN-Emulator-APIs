#!/usr/bin/env python3
"""
Fetches the live OpenAPI schema from a running WAN-Emulator appliance and
saves it next to this script as openapi.json, for Redoc (redoc.html) or any
other OpenAPI-driven doc generator to render.

FastAPI auto-generates this schema from WANFastApi.py's routes/Pydantic
models, so this is always in sync with the appliance's actual API surface -
no hand-maintained copy to drift.

Usage:
    python export_openapi.py --base-url https://wanemu.example.com \
        --username admin --password ***
"""
import argparse
import json
import os
import sys

import requests


def fetch_openapi_schema(base_url: str, username: str, password: str) -> dict:
    session = requests.Session()
    login_resp = session.post(
        f"{base_url}/login",
        data={"username": username, "password": password},
        allow_redirects=True,
    )
    login_resp.raise_for_status()

    schema_resp = session.get(f"{base_url}/API/openapi.json")
    schema_resp.raise_for_status()
    return schema_resp.json()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True, help="e.g. https://wanemu.example.com")
    parser.add_argument("--username", default=os.environ.get("WANEMU_USER"))
    parser.add_argument("--password", default=os.environ.get("WANEMU_PASS"))
    parser.add_argument(
        "--out", default=os.path.join(os.path.dirname(__file__), "openapi.json")
    )
    args = parser.parse_args()

    if not args.username or not args.password:
        print("Error: --username/--password or WANEMU_USER/WANEMU_PASS env vars are required.", file=sys.stderr)
        sys.exit(1)

    schema = fetch_openapi_schema(args.base_url.rstrip("/"), args.username, args.password)
    with open(args.out, "w") as f:
        json.dump(schema, f, indent=2)
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
