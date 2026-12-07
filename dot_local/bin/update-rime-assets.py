"""Update selected upstream Rime assets in the chezmoi checkout."""

import argparse
import gzip
import hashlib
from io import BytesIO
from pathlib import Path, PurePosixPath
import re
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import quote
from urllib.request import Request, urlopen
from zipfile import BadZipFile, ZipFile


RIME = Path("AppData/Roaming/Rime")
SOURCES = Path(".asset-sources")
ICE_FILES = {
    "default.yaml", "weasel.yaml", "squirrel.yaml", "rime_ice.dict.yaml",
    "rime_ice.schema.yaml", "melt_eng.dict.yaml", "melt_eng.schema.yaml",
    "radical_pinyin.dict.yaml", "radical_pinyin.schema.yaml", "t9.schema.yaml",
    "double_pinyin.schema.yaml", "symbols_v.yaml", "symbols_caps_v.yaml",
    *(f"double_pinyin_{variant}.schema.yaml"
      for variant in ("abc", "flypy", "jiajia", "mspy", "sogou", "ziguang")),
}
ICE_DIRS = {"cn_dicts", "en_dicts", "opencc", "lua", "lua/cold_word_drop"}
BILINGUAL_FILES = {
    "lua/bilingual_hint.lua", "opencc/bilingual_en_zh.json", "opencc/bilingual_en_zh.ocd2",
    "opencc/bilingual_zh_en.json", "opencc/bilingual_zh_en.ocd2", "opencc/wordfreq-NOTICE.md",
}
QWEN_FILES = {
    "cs_ai.dict.yaml": "cn_dicts/cs_ai.dict.yaml",
    "qwen14b-zh-hans.gram": "qwen14b-zh-hans.gram",
}


def download(url):
    request = Request(url, headers={"User-Agent": "chezmoi-rime-assets"})
    limit = 128 * 1024 * 1024
    with urlopen(request, timeout=60) as response:
        data = response.read(limit + 1)
    if not data or len(data) > limit:
        raise ValueError(f"Unexpected download size: {url}")
    return data


def is_ice_asset(name):
    path = PurePosixPath(name)
    return name in ICE_FILES or (
        path.parent.as_posix() in ICE_DIRS and not path.name.startswith(".")
        and name not in BILINGUAL_FILES and name != "cn_dicts/cs_ai.dict.yaml"
    )


def source_archive(repo, revision, selected, required):
    url = f"https://codeload.github.com/{repo}/zip/{quote(revision, safe='')}"
    with ZipFile(BytesIO(download(url))) as archive:
        entries = {
            item.filename.partition("/")[2]: item
            for item in archive.infolist()
            if not item.is_dir()
        }
        missing = (required | {"LICENSE"}) - entries.keys()
        if missing:
            raise ValueError(f"{repo} is missing: {', '.join(sorted(missing))}")
        assets = {RIME / name: archive.read(item) for name, item in entries.items()
                  if selected(name)}
        project = repo.rsplit("/", 1)[-1]
        assets[SOURCES / f"{project}.LICENSE"] = archive.read(entries["LICENSE"])
        assets[SOURCES / f"{project}-version.txt"] = f"{repo} {revision}\n".encode()
        return assets


def qwen_release(version):
    repo = "mizorewww/rime-qwen-freq"
    tag = quote(version, safe="")
    url = f"https://github.com/{repo}/releases/download/{tag}"
    checksums = {}
    for line in download(f"{url}/SHA256SUMS.txt").decode().splitlines():
        if line.strip():
            digest, name = line.split(maxsplit=1)
            checksums[name.lstrip("*")] = digest.lower()

    assets = {}
    for name, destination in QWEN_FILES.items():
        archive_name = f"{name}.gz"
        compressed = download(f"{url}/{archive_name}")
        if hashlib.sha256(compressed).hexdigest() != checksums.get(archive_name):
            raise ValueError(f"SHA-256 verification failed: {archive_name}")
        assets[RIME / destination] = gzip.decompress(compressed)
    assets[SOURCES / "rime-qwen-freq.LICENSE"] = download(
        f"https://raw.githubusercontent.com/{repo}/{tag}/LICENSE",
    )
    assets[SOURCES / "rime-qwen-freq-version.txt"] = f"{repo} {version}\n".encode()
    return assets


def add_qwen_import(dictionary):
    lines = dictionary.splitlines(keepends=True)
    try:
        start = next(i for i, line in enumerate(lines)
                     if re.fullmatch(rb"import_tables:[ \t]*(?:#.*)?", line.rstrip(b"\r\n")))
    except StopIteration:
        raise ValueError("Missing import_tables in rime_ice.dict.yaml") from None
    index = start + 1
    for i in range(index, len(lines)):
        line = lines[i].rstrip(b"\r\n")
        if line and not line.startswith((b" ", b"\t", b"#")):
            break
        if re.fullmatch(rb"[ \t]+-[ \t]+cn_dicts/cs_ai[ \t]*(?:#.*)?", line):
            return dictionary
        if line.lstrip().startswith(b"- "):
            index = i + 1
    newline = b"\r\n" if lines[start].endswith(b"\r\n") else b"\n"
    lines.insert(index, b"  - cn_dicts/cs_ai" + newline)
    return b"".join(lines)


def write_assets(source, assets):
    with TemporaryDirectory(prefix=".rime-assets-", dir=source) as directory:
        staging = Path(directory)
        for name, data in assets.items():
            target = source / name
            if target.is_file():
                current = target.read_bytes()
                if name.is_relative_to(RIME) and name.suffix in {".yaml", ".lua", ".txt", ".json"}:
                    crlf = current.count(b"\r\n")
                    lf = current.count(b"\n")
                    if lf and crlf == lf:
                        data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
                    elif lf and not crlf:
                        data = data.replace(b"\r\n", b"\n")
                if current == data:
                    continue
            prepared = staging / name
            prepared.parent.mkdir(parents=True, exist_ok=True)
            prepared.write_bytes(data)
        for name in sorted(assets):
            prepared = staging / name
            if prepared.is_file():
                target = source / name
                target.parent.mkdir(parents=True, exist_ok=True)
                prepared.replace(target)
                print(f"Updated: {name.as_posix()}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="chezmoi source directory")
    parser.add_argument("--ice", metavar="REV", help="rime-ice Git revision")
    parser.add_argument("--bilingual", metavar="REV", help="rime-bilingual Git revision")
    parser.add_argument("--qwen", metavar="TAG", help="rime-qwen-freq release tag")
    args = parser.parse_args()
    if not (args.ice or args.bilingual or args.qwen):
        parser.error("specify --ice, --bilingual, or --qwen")
    try:
        source = args.source or Path(subprocess.check_output(
            ["chezmoi", "source-path"], text=True, encoding="utf-8",
        ).strip())
        assets = {}
        if args.ice:
            assets.update(source_archive("iDvel/rime-ice", args.ice, is_ice_asset, ICE_FILES))
        if args.bilingual:
            assets.update(source_archive("0nikod/rime-bilingual", args.bilingual,
                                         BILINGUAL_FILES.__contains__, BILINGUAL_FILES))
        if args.qwen:
            assets.update(qwen_release(args.qwen))
        for destination in QWEN_FILES.values():
            path = RIME / destination
            if path not in assets and not (source / path).is_file():
                raise ValueError(f"Missing required asset {path.as_posix()}; specify --qwen TAG")
        if args.ice or args.qwen:
            dictionary = RIME / "rime_ice.dict.yaml"
            if dictionary not in assets:
                assets[dictionary] = (source / dictionary).read_bytes()
            assets[dictionary] = add_qwen_import(assets[dictionary])
        write_assets(source, assets)
    except (OSError, ValueError, BadZipFile, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Update failed: {error}\n")


if __name__ == "__main__":
    main()
