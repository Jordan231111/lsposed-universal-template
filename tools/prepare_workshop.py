"""Notify only explicitly registered public editions after the signed release is live."""
import json
import os
import re
import time
import urllib.request


def notify(variant, commit):
    data = json.dumps({"variant": variant, "module": commit}).encode()
    url = "https://verify-ae-modmenu.vercel.app/api/catalog/prepare"
    for attempt in range(5):
        request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=55) as response:
                result = json.load(response)
            if result.get("variant") == variant and result.get("status") in ("preparing", "ready"):
                print(variant, result["status"])
                return
        except OSError as error:
            if attempt == 4:
                raise RuntimeError(f"Could not schedule {variant}") from error
        time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"Unexpected Workshop response for {variant}")


if __name__ == "__main__":
    commit = os.environ["GITHUB_SHA"]
    variants = os.environ["WORKSHOP_VARIANTS"].split()
    if (not re.fullmatch("[0-9a-f]{40}", commit) or not variants
            or any(not re.fullmatch("[a-z0-9-]{1,100}", v) for v in variants)):
        raise SystemExit("Expected registered variants and a full commit ID")
    for variant in dict.fromkeys(variants):
        notify(variant, commit)
