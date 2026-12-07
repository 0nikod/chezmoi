"""Find newer upstream assets and prepare a validated Git patch."""

import argparse
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
from urllib.parse import unquote, urlsplit
from urllib.request import Request, urlopen


SOURCES = Path(".asset-sources")
RIME = Path("AppData/Roaming/Rime")
MPV = Path("dot_config/mpv")
MPV_SCRIPT = Path("dot_local/bin/update-mpv-assets.py")
RIME_SCRIPT = Path("dot_local/bin/update-rime-assets.py")
ICE = "iDvel/rime-ice"
BILINGUAL = "0nikod/rime-bilingual"
QWEN = "mizorewww/rime-qwen-freq"
MODERNZ = "Samillion/ModernZ"
THUMBFAST = "po5/thumbfast"


def git(*args):
    return subprocess.check_output(["git", *args])


def revision(repo):
    sha = git("ls-remote", "--exit-code", f"https://github.com/{repo}.git", "HEAD").split()[0]
    if not re.fullmatch(rb"[0-9a-f]{40}", sha):
        raise ValueError(f"Could not resolve {repo} HEAD")
    return sha.decode()


def release(repo):
    base = f"https://github.com/{repo}/releases"
    request = Request(f"{base}/latest", headers={"User-Agent": "chezmoi-upstream-update"})
    with urlopen(request, timeout=30) as response:
        path = unquote(urlsplit(response.geturl()).path)
    prefix = f"/{repo}/releases/tag/"
    tag = path.removeprefix(prefix)
    if not path.startswith(prefix) or not re.fullmatch(r"[\w][\w./+-]*", tag):
        raise ValueError(f"Could not resolve the latest stable release for {repo}")
    return tag


def recorded_version(repo):
    name = repo.split("/")[1]
    first_line = (SOURCES / f"{name}-version.txt").read_text(encoding="utf-8").splitlines()[0]
    return first_line.partition(" ")[2] or "local snapshot"


def update(target):
    changes = []
    if target in ("all", "mpv"):
        current = dict(line.split(maxsplit=1) for line in
                       (SOURCES / "mpv-versions.txt").read_text(encoding="utf-8").splitlines())
        modernz, thumbfast = release(MODERNZ), revision(THUMBFAST)
        for name, version in (("ModernZ", modernz), ("thumbfast", thumbfast)):
            if current[name] != version:
                changes.append((name, current[name], version))
        if changes:
            subprocess.run([sys.executable, MPV_SCRIPT, "--source", ".",
                            "--modernz", modernz, "--thumbfast", thumbfast], check=True)

    if target in ("all", "rime"):
        args = []
        for repo, option, resolve in ((ICE, "--ice", revision), (BILINGUAL, "--bilingual", revision),
                                      (QWEN, "--qwen", release)):
            current, newest = recorded_version(repo), resolve(repo)
            if current != newest:
                changes.append((repo, current, newest))
                args.extend((option, newest))
        if args:
            subprocess.run([sys.executable, RIME_SCRIPT, "--source", ".", *args], check=True)
    return changes


def validate(paths):
    rime = runpy.run_path(str(RIME_SCRIPT))
    mpv = runpy.run_path(str(MPV_SCRIPT))
    rime_assets = set(rime["QWEN_FILES"].values()) | rime["BILINGUAL_FILES"]
    mpv_assets = mpv["MODERNZ_FILES"].keys() | {mpv["THUMBFAST_FILE"]}
    metadata = {"ModernZ.LICENSE", "thumbfast.LICENSE", "mpv-versions.txt"}
    for repo in (ICE, BILINGUAL, QWEN):
        project = repo.split("/")[1]
        metadata.update((f"{project}.LICENSE", f"{project}-version.txt"))

    for path in paths:
        parts = path.parts
        private = any(part in {"build", "sync", "installation.yaml", "user.yaml"}
                      or ".userdb" in part.lower() for part in parts)
        if not private and path.is_relative_to(RIME):
            name = path.relative_to(RIME).as_posix()
            if (name in rime_assets or (rime["is_ice_asset"](name)
                                        and not name.endswith(".custom.yaml"))):
                continue
        if not private and path.is_relative_to(MPV) and path.relative_to(MPV).as_posix() in mpv_assets:
            continue
        if path.parent == SOURCES and path.name in metadata:
            continue
        raise ValueError(f"Unexpected change: {path.as_posix()}")

    for name in mpv_assets:
        if not mpv["valid_asset"](name, (MPV / name).read_bytes()):
            raise ValueError(f"Invalid mpv asset: {name}")
    for name in rime_assets:
        if not (RIME / name).stat().st_size:
            raise ValueError(f"Empty Rime asset: {name}")
    dictionary = (RIME / "rime_ice.dict.yaml").read_bytes()
    if rime["add_qwen_import"](dictionary) != dictionary or len(re.findall(
        rb"(?m)^[ \t]+-[ \t]+cn_dicts/cs_ai(?:[ \t]*(?:#.*)?)\r?$", dictionary,
    )) != 1:
        raise ValueError("Expected one cs_ai import in rime_ice.dict.yaml")
    if b'"grammar/language": qwen14b-zh-hans' not in (RIME / "rime_ice.custom.yaml").read_bytes():
        raise ValueError("The required Qwen grammar patch is missing")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", required=True, choices=("all", "mpv", "rime"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if git("status", "--porcelain"):
        parser.error("start from a clean checkout")

    changes = update(args.target)
    git("add", "--all")
    paths = [Path(os.fsdecode(item)) for item in git(
        "diff", "--cached", "--name-only", "-z",
    ).split(b"\0") if item]
    validate(paths)
    subprocess.run(["git", "diff", "--cached", "--check"], check=True)

    args.output.mkdir(parents=True, exist_ok=True)
    summary = "## Upstream asset update\n\n"
    if paths:
        summary += "| Project | Previous | Candidate |\n| --- | --- | --- |\n"
        summary += "".join(f"| {project} | `{old}` | `{new}` |\n" for project, old, new in changes)
        (args.output / "assets.patch").write_bytes(git("diff", "--cached", "--binary"))
    else:
        summary += "All selected assets are current.\n"
    (args.output / "summary.md").write_text(summary, encoding="utf-8")
    print(summary)
    if output := os.environ.get("GITHUB_OUTPUT"):
        rime_changed = any(path.is_relative_to(RIME) for path in paths)
        with open(output, "a", encoding="utf-8") as stream:
            stream.write(f"changed={str(bool(paths)).lower()}\n")
            stream.write(f"rime_changed={str(rime_changed).lower()}\n")


if __name__ == "__main__":
    main()
