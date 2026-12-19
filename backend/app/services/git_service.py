from pathlib import Path, PureWindowsPath
import re
import shutil
import stat
import tempfile
import time
from urllib.parse import quote
import httpx
import zipfile

MAX_ZIP_SIZE_BYTES = 50 * 1024 * 1024
MAX_EXPANDED_BYTES = 150 * 1024 * 1024
MAX_MEMBERS = 5000


def remove_checkout(target):
    import os
    from app.config import settings

    target = Path(target).resolve()
    if target.parent != Path(settings.STORAGE_DIR).resolve():
        raise ValueError("Invalid repository storage location.")

    def retry_readonly(function, path, error):
        if not isinstance(error[1], PermissionError):
            raise error[1]
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
        function(path)

    shutil.rmtree(target, onerror=retry_readonly)


class GitService:
    @staticmethod
    def normalize_github_url(raw_url, branch="main"):
        url = raw_url.strip().rstrip("/")
        url = re.sub(r"^git@github\.com:", "https://github.com/", url)
        match = re.fullmatch(
            r"(?:https?://)?(github\.com|gitlab\.com)/([\w.-]+)/([\w.-]+)(?:/(?:tree|blob)/([\w.-]+)(?:/.*)?)?", url, re.ASCII
        )
        if not match or any(part in {".", ".."} for part in match.groups()[:3]):
            raise ValueError("Enter a public GitHub or GitLab repository URL.")
        host, owner, repo, detected_branch = match.groups()
        branch = detected_branch or branch
        if not re.fullmatch(r"[\w][\w./-]{0,180}", branch) or ".." in branch:
            raise ValueError("Invalid branch name.")
        repo = repo.removesuffix(".git")
        if not repo or repo in {".", ".."}:
            raise ValueError("Invalid repository name.")
        return f"https://{host}/{owner}/{repo}", branch

    @staticmethod
    def clone_repository(github_url, target_dir, branch="main", snapshot_path=None):
        """Fetch the public source snapshot with the same expansion limits as a ZIP upload."""
        from app.config import settings

        url, branch = GitService.normalize_github_url(github_url, branch)
        target = Path(target_dir).resolve()
        storage = Path(settings.STORAGE_DIR).resolve()
        if target.parent != storage:
            return False, "Invalid repository storage location."
        host, owner, repo = url.removeprefix("https://").split("/")
        deadline = time.monotonic() + 90
        try:
            with tempfile.TemporaryDirectory(dir=storage) as work, httpx.Client(timeout=20) as client:
                archive = Path(work) / "snapshot.zip"
                for ref in dict.fromkeys([branch, "HEAD"]):
                    ref = quote(ref, safe="/")
                    source = (f"https://codeload.github.com/{owner}/{repo}/zip/{ref}" if host == "github.com"
                              else f"{url}/-/archive/{ref}/{repo}.zip")
                    with client.stream("GET", source) as response:
                        if response.status_code == 404:
                            continue
                        response.raise_for_status()
                        size = 0
                        with archive.open("wb") as output:
                            for block in response.iter_bytes(65536):
                                size += len(block)
                                if size > MAX_ZIP_SIZE_BYTES or time.monotonic() > deadline:
                                    return False, "Repository exceeds the download size or time limit."
                                output.write(block)
                    staged = Path(work) / "source"
                    success, message = GitService.extract_zip(archive, staged)
                    if not success:
                        return False, message
                    if target.exists():
                        remove_checkout(target)
                    staged.rename(target)
                    if snapshot_path is not None:
                        shutil.copyfile(archive, snapshot_path)
                    return True, "Repository downloaded."
            return False, "Public repository or branch could not be found."
        except (OSError, httpx.HTTPError):
            return False, "Repository download failed. Check the URL and network connection."

    @staticmethod
    def extract_zip(zip_path, target_dir):
        root = Path(target_dir).resolve()
        try:
            if Path(zip_path).stat().st_size > MAX_ZIP_SIZE_BYTES:
                return False, "ZIP exceeds the 50 MiB upload limit."
            with zipfile.ZipFile(zip_path) as archive:
                members = archive.infolist()
                if len(members) > MAX_MEMBERS or sum(m.file_size for m in members) > MAX_EXPANDED_BYTES:
                    return False, "Archive exceeds extraction limits."
                for member in members:
                    path = PureWindowsPath(member.filename)
                    if (path.anchor or ".." in path.parts or any(":" in part or part.endswith((" ", ".")) or PureWindowsPath(part).is_reserved() for part in path.parts)
                            or stat.S_ISLNK(member.external_attr >> 16)):
                        return False, "Unsupported archive entry."
                root.mkdir(parents=True, exist_ok=False)
                archive.extractall(root)
            children = list(root.iterdir())
            if len(children) == 1 and children[0].is_dir():
                folder = children[0]
                if not (folder / folder.name).exists():
                    for item in folder.iterdir():
                        item.rename(root / item.name)
                    folder.rmdir()
            return True, "Archive extracted."
        except (OSError, ValueError, RuntimeError, zipfile.BadZipFile) as exc:
            return False, f"Cannot extract archive: {exc}"
