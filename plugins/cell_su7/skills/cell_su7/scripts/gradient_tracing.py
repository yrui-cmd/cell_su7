"""Opt-in recognition transport. No discovery, retries or automatic upgrades."""

import json
import mimetypes
import platform
import re
import urllib.request
from pathlib import Path

import xiaomiao


CREDITS = 5
ORIGIN = "https://xiaomiao-ai.com"
SUBMIT = "/api/internal/hd-images"
JOBS = "/api/hd-images"
JOB_ID = re.compile(r"hdimg_[0-9a-f]{20}")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def token():
    if platform.system() != "Windows":
        return xiaomiao.get_token()
    import win32crypt
    path = Path.home() / ".codex/secrets/xiaomiao-api-key.dpapi"
    encrypted = bytes.fromhex(path.read_text(encoding="utf-8-sig").strip())
    clear = win32crypt.CryptUnprotectData(encrypted, None, None, None, 0)[1]
    return clear.decode("utf-16-le").strip()


def check_input(path):
    from PIL import Image
    if mimetypes.guess_type(path.name)[0] not in {"image/png", "image/jpeg", "image/webp"}:
        raise ValueError("Expected a PNG, JPEG or WebP filename")
    if path.stat().st_size > 10 * 1024 * 1024:
        raise ValueError("Recognition input exceeds 10 MB")
    with Image.open(path) as image:
        if image.format not in {"PNG", "JPEG", "WEBP"} or image.width * image.height > 32_000_000:
            raise ValueError("Expected a PNG, JPEG or WebP up to 32 megapixels")
        image.verify()


def check_balance(balance):
    available = balance.get("available_credits")
    if (balance.get("ok", True) is not True or balance.get("can_submit") is not True
            or balance.get("required_credits") != CREDITS or type(available) is not int
            or available < CREDITS):
        raise ValueError("Cannot confirm sufficient credits at the approved price")


def result_path(image_id, *, download=False, url=None):
    if not JOB_ID.fullmatch(image_id or ""):
        raise ValueError("Invalid gradient recognition id")
    suffix = f"/{image_id}" + ("/result" if download else "")
    # Only accept a receipt URL for this exact job on the configured service.
    for base in (JOBS, SUBMIT):
        path = base + suffix
        if url in (path, ORIGIN + path):
            return path
    return JOBS + suffix


def api(action, *, image_path=None, image_id=None, output_path=None, url=None,
        approve_high_cost=False, idempotency_key=None):
    method, options = "GET", {}
    if action == "upload":
        if approve_high_cost is not True or not idempotency_key:
            raise ValueError("CREDIT_CONFIRM_REQUIRED")
        method, path = "POST", SUBMIT
        data, content_type = xiaomiao.image_form(Path(image_path))
        options.update(data=data, content_type=content_type, idempotency_key=idempotency_key)
    elif action == "balance":
        path = JOBS + "/balance"
    elif action in ("status", "download"):
        path = result_path(image_id, download=action == "download", url=url)
    else:
        raise ValueError("Unsupported recognition action")
    status, body, _ = xiaomiao.request(
        method, ORIGIN + path, token=token(),
        opener=urllib.request.build_opener(NoRedirect()).open, **options)
    if status == 410 and action == "status":
        return {"status": "expired"}
    if 400 <= status < 500 and status not in (408, 409, 429):
        raise ValueError(f"Gradient recognition {action} rejected (HTTP {status})")
    if status not in (200, 201):
        raise RuntimeError(f"Gradient recognition {action} failed (HTTP {status})")
    if action == "download":
        Path(output_path).write_bytes(body)
        return {"ok": True}
    reply = json.loads(body)
    if not isinstance(reply, dict) or reply.get("ok") is False:
        raise ValueError("Invalid recognition response")
    if action == "status" and reply.get("image_id", image_id) != image_id:
        raise ValueError("Recognition receipt does not match the original job")
    return reply
