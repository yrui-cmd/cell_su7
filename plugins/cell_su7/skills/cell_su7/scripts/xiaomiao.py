#!/usr/bin/env python3
"""Cross-platform Xiaomiao adapter used by the macOS Cell_ppt workflow."""

from __future__ import annotations

import argparse
import json
import mimetypes
import platform
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path


SERVICE = "cell-ppt-xiaomiao"
ORIGIN = "https://xiaomiao-ai.com"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def get_token() -> str:
    if platform.system() != "Darwin":
        raise RuntimeError("Python credential lookup is supported on macOS; Windows uses xiaomiao.ps1 with DPAPI.")
    account = subprocess.run(["id", "-un"], check=True, text=True, capture_output=True).stdout.strip()
    proc = subprocess.run(
        ["security", "find-generic-password", "-s", SERVICE, "-a", account, "-w"],
        text=True,
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RuntimeError("Xiaomiao API key is not configured. Codex must request it in chat and configure macOS Keychain automatically through standard input.")
    return proc.stdout.strip()


def request(method: str, url: str, *, token: str | None = None, data: bytes | None = None, content_type: str | None = None,
            idempotency_key=None):
    if not url.startswith(ORIGIN + "/api/"):
        raise ValueError("Recognition requires the official Xiaomiao API")
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if content_type:
        headers["Content-Type"] = content_type
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    open_request = urllib.request.build_opener(NoRedirect()).open
    try:
        with open_request(req, timeout=90) as response:
            return response.status, response.read(), response.headers.get_content_type()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), exc.headers.get_content_type()


def json_body(body: bytes):
    try:
        return json.loads(body.decode("utf-8"))
    except Exception:
        return {"raw": body.decode("utf-8", errors="replace")}


def image_form(image: Path):
    image = image.expanduser().resolve()
    if image.stat().st_size > 10 * 1024 * 1024:
        raise ValueError("The image exceeds Xiaomiao's 10 MB limit.")
    mime = mimetypes.guess_type(image.name)[0]
    if mime not in ("image/png", "image/jpeg", "image/webp"):
        raise ValueError("Xiaomiao accepts PNG, JPEG, or WebP files.")
    filename = image.name.replace('"', '_').replace('\r', '_').replace('\n', '_')
    boundary = f"cell-ppt-{uuid.uuid4().hex}"
    prefix = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{filename}\"\r\n"
        f"Content-Type: {mime}\r\n\r\n"
    ).encode()
    payload = prefix + image.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    return payload, f"multipart/form-data; boundary={boundary}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["health", "verify", "upload", "status", "download"])
    parser.add_argument("--image-path", type=Path)
    parser.add_argument("--image-id")
    parser.add_argument("--output-path", type=Path)
    parser.add_argument("--base-url", default=ORIGIN, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.base_url.rstrip("/") != ORIGIN:
        parser.error("Recognition requires the official Xiaomiao API")
    root = ORIGIN
    if args.action == "health":
        status, body, _ = request("GET", f"{root}/api/health")
        if status >= 400:
            raise SystemExit(f"Xiaomiao health check failed (HTTP {status}).")
        print(json.dumps(json_body(body), ensure_ascii=False))
        return 0

    token = get_token()
    try:
        if args.action == "verify":
            status, body, _ = request("GET", f"{root}/api/images/__codex_connection_probe__", token=token)
            if status == 404:
                print(json.dumps({"ok": True, "authenticated": True, "service": "xiaomiao", "credits_charged": 0}))
                return 0
            if status in (401, 403):
                raise SystemExit(f"Xiaomiao API-key authentication failed (HTTP {status}).")
            raise SystemExit(f"Unexpected authentication response (HTTP {status}): {json_body(body)}")

        if args.action == "upload":
            if not args.image_path:
                raise SystemExit("--image-path is required")
            try:
                payload, content_type = image_form(args.image_path)
            except ValueError as error:
                raise SystemExit(str(error)) from error
            status, body, _ = request(
                "POST",
                f"{root}/api/images",
                token=token,
                data=payload,
                content_type=content_type,
            )
        elif args.action == "status":
            if not args.image_id:
                raise SystemExit("--image-id is required")
            safe_id = urllib.parse.quote(args.image_id, safe="")
            status, body, _ = request("GET", f"{root}/api/images/{safe_id}", token=token)
        else:
            if not args.image_id or not args.output_path:
                raise SystemExit("--image-id and --output-path are required")
            safe_id = urllib.parse.quote(args.image_id, safe="")
            status, body, content_type = request("GET", f"{root}/api/images/{safe_id}/result", token=token)
            if status != 200:
                raise SystemExit(f"Download failed (HTTP {status}): {json_body(body)}")
            args.output_path.parent.mkdir(parents=True, exist_ok=True)
            args.output_path.write_bytes(body)
            print(json.dumps({"ok": True, "output_path": str(args.output_path.resolve()), "content_type": content_type}))
            return 0
        if not 200 <= status < 300:
            raise SystemExit(f"Xiaomiao request failed (HTTP {status}): {json_body(body)}")
        print(json.dumps(json_body(body), ensure_ascii=False))
        return 0
    finally:
        token = ""


if __name__ == "__main__":
    raise SystemExit(main())
