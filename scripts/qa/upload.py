"""Upload a verified QA video/image to GitHub; never print credentials or error bodies."""

import json
import mimetypes
import os
from pathlib import Path
import sys
import urllib.error
import urllib.parse
import urllib.request


def upload(path):
    root = (Path(__file__).resolve().parents[2] / "qa-results").resolve()
    source = Path(path)
    resolved = source.resolve(strict=True)
    if source.is_symlink() or root not in resolved.parents:
        raise ValueError("Only run-owned qa-results files may be uploaded")
    if resolved.suffix.lower() not in (".webm", ".mp4", ".png"):
        raise ValueError("Only verified playable video or PNG evidence may be uploaded")
    if not 0 < resolved.stat().st_size <= 25 * 1024 * 1024:
        raise ValueError("Evidence is empty or exceeds the upload size cap")
    token = os.environ.get("QA_EVIDENCE_TOKEN")
    repo_id = os.environ.get("REPO_ID", "")
    if not token or not repo_id.isdigit():
        raise ValueError("QA_EVIDENCE_TOKEN or numeric REPO_ID missing; use artifacts/text")
    mime = mimetypes.guess_type(resolved.name)[0] or "application/octet-stream"
    query = urllib.parse.urlencode({
        "name": resolved.name, "content_type": mime, "repository_id": repo_id,
    })
    request = urllib.request.Request(
        f"https://uploads.github.com/user-attachments/assets?{query}",
        data=resolved.read_bytes(), method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/octet-stream", "Accept": "application/json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    # Never follow a redirect with the bearer header to another destination.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *_):
            return None

    with urllib.request.build_opener(NoRedirect).open(request, timeout=60) as response:
        url = json.load(response)["url"]
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc != "github.com" or not parsed.path.startswith(
        "/user-attachments/assets/"
    ):
        raise ValueError("Upload did not return a recognized GitHub asset URL")
    print(url)


if __name__ == "__main__":
    try:
        upload(sys.argv[1])
    except urllib.error.HTTPError as error:
        print(f"Evidence upload HTTP {error.code}; retain artifacts/text instead", file=sys.stderr)
        sys.exit(1)
    except (ValueError, KeyError, OSError, IndexError) as error:
        print(f"Evidence upload unavailable ({type(error).__name__}); retain artifacts/text", file=sys.stderr)
        sys.exit(1)
