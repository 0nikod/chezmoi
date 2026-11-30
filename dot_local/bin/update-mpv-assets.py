"""Install or update ModernZ and thumbfast for mpv."""
import argparse
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.parse import quote, unquote
from urllib.request import Request, urlopen

RAW = "https://raw.githubusercontent.com/"
MODERNZ_RELEASES = "https://github.com/Samillion/ModernZ/releases/"
MODERNZ_FILES = {
    "scripts/modernz.lua": "modernz.lua",
    "fonts/modernz-icons.ttf": "modernz-icons.ttf",
    "script-opts/modernz-locale.json": "extras/locale/modernz-locale.json",
}
THUMBFAST_FILE = "scripts/thumbfast.lua"
ASSET_NAMES = (*MODERNZ_FILES, THUMBFAST_FILE)


def download(url):
    request = Request(url, headers={"User-Agent": "chezmoi-mpv-assets"})
    with urlopen(request, timeout=30) as response:
        data = response.read(8 * 1024 * 1024 + 1)
    if not data or len(data) > 8 * 1024 * 1024:
        raise ValueError(f"Unexpected response size: {url}")
    return data


def latest_modernz_tag():
    try:
        release = download("https://api.github.com/repos/Samillion/ModernZ/releases/latest")
        tag = json.loads(release)["tag_name"]
    except HTTPError as error:
        if error.code not in (403, 429):
            raise
        request = Request(MODERNZ_RELEASES + "latest",
                          headers={"User-Agent": "chezmoi-mpv-assets"})
        with urlopen(request, timeout=30) as response:
            prefix = MODERNZ_RELEASES + "tag/"
            url = response.geturl()
        tag = unquote(url.removeprefix(prefix)) if url.startswith(prefix) else ""
    if not isinstance(tag, str) or not tag:
        raise ValueError("GitHub did not return a ModernZ release tag")
    return tag


def fetch_assets():
    tag = latest_modernz_tag()
    print(f"ModernZ {tag}; thumbfast HEAD")
    modernz = f"{RAW}Samillion/ModernZ/{quote(tag, safe='')}/"
    urls = {
        **{name: modernz + path for name, path in MODERNZ_FILES.items()},
        THUMBFAST_FILE: f"{RAW}po5/thumbfast/HEAD/thumbfast.lua",
    }
    assets = {}
    for name, url in urls.items():
        data = download(url)
        if not valid_asset(name, data):
            raise ValueError(f"Invalid asset: {url}")
        assets[name] = data
    return assets


def valid_asset(name, data):
    if name.endswith(".lua"):
        source = data.decode("utf-8-sig")
        return "mp." in source and not source.lstrip().startswith("<")
    if name.endswith(".ttf"):
        return data.startswith(b"\x00\x01\x00\x00")
    locale = json.loads(data)
    return isinstance(locale, dict) and bool(locale.get("zh"))


def bootstrap_assets(cache, target):
    for root in (cache, target):
        try:
            assets = {name: (root / name).read_bytes() for name in ASSET_NAMES}
            if all(valid_asset(name, data) for name, data in assets.items()):
                print(f"Reusing installed assets from {root}")
                return assets
        except (OSError, ValueError):
            continue
    return fetch_assets()


def install(root, assets):
    # Stage every changed file before replacing any installed file.
    root.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".mpv-assets-", dir=root) as temp:
        changes = []
        for name, data in assets.items():
            dest = root / name
            if dest.is_file() and not dest.is_symlink() and dest.read_bytes() == data:
                print(f"Unchanged: {name}")
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            stage = Path(temp) / dest.name
            stage.write_bytes(data)
            changes.append((stage, dest))
        for stage, dest in changes:
            stage.replace(dest)
            print(f"Updated:   {dest.relative_to(root)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bootstrap", nargs=2, type=Path, metavar=("SOURCE", "TARGET"),
                        help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        if args.bootstrap:
            source, target = args.bootstrap
        else:
            source = Path(subprocess.check_output(["chezmoi", "source-path"], text=True,
                                                  encoding="utf-8").strip())
            relative = "AppData/Roaming/mpv" if os.name == "nt" else "dot_config/mpv"
            target = Path(subprocess.check_output(
                ["chezmoi", "target-path", str(source / relative)],
                text=True, encoding="utf-8").strip())

        cache = source / "dot_config/mpv"
        print(f"Source: {cache}", flush=True)
        assets = bootstrap_assets(cache, target) if args.bootstrap else fetch_assets()
        install(cache, assets)
        if args.bootstrap:
            # This apply has already read the source tree. Seed the first deployment.
            install(target, assets)
        else:
            subprocess.run(
                ["chezmoi", "apply", "--error-on-conflict", "--exclude=scripts",
                 "--parent-dirs", *(str(target / name) for name in assets)],
                check=True,
            )
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Update failed: {error}\n")


if __name__ == "__main__":
    main()
