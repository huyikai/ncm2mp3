#!/usr/bin/env python3
"""
NCM to MP3/FLAC converter.

Decrypts .ncm files (NetEase Cloud Music proprietary format)
and outputs standard .mp3 or .flac files with metadata preserved.
"""

import os
import sys
import json
import base64
import struct
import binascii
import argparse
from pathlib import Path

from Crypto.Cipher import AES
from mutagen.mp3 import MP3
from mutagen.flac import FLAC
from mutagen.id3 import ID3, APIC, TIT2, TPE1, TALB


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_INPUT_DIR = BASE_DIR / "input"
DEFAULT_OUTPUT_DIR = BASE_DIR / "output"

MAGIC_HEADER = b"\x43\x54\x45\x4e\x46\x44\x41\x4d"  # "CTENFDAM"
CORE_KEY = binascii.a2b_hex("687A4852416D736F356B496E62617857")
META_KEY = binascii.a2b_hex("2331346C6A6B5F215C5D2630553C2728")


def _unpad(data: bytes) -> bytes:
    pad_len = data[-1]
    return data[:-pad_len]


def _build_key_box(key: bytes) -> list[int]:
    key_len = len(key)
    box = list(range(256))
    j = 0
    for i in range(256):
        j = (box[i] + j + key[i % key_len]) & 0xFF
        box[i], box[j] = box[j], box[i]
    return box


def _rc4_stream_box(box: list[int]) -> list[int]:
    stream = []
    for i in range(1, 257):
        si = box[i & 0xFF]
        sj = box[(si + i) & 0xFF]
        stream.append(box[(si + sj) & 0xFF])
    return stream


def decrypt_ncm(input_path: str, output_dir: str | None = None) -> str | None:
    """
    Decrypt a single .ncm file and write the output audio file.

    Returns the output file path on success, None on failure.
    """
    input_path = Path(input_path)
    if not input_path.exists():
        print(f"  [错误] 文件不存在: {input_path}")
        return None

    with open(input_path, "rb") as f:
        header = f.read(8)
        if header != MAGIC_HEADER:
            print(f"  [错误] 不是有效的 NCM 文件: {input_path}")
            return None

        f.seek(2, 1)

        # --- Decrypt the RC4 key ---
        key_length = struct.unpack("<I", f.read(4))[0]
        key_data = bytearray(f.read(key_length))
        for i in range(len(key_data)):
            key_data[i] ^= 0x64
        crypto = AES.new(CORE_KEY, AES.MODE_ECB)
        key_data = _unpad(crypto.decrypt(bytes(key_data)))
        # skip "neteasecloudmusic" prefix
        key_data = key_data[17:]

        # --- Decrypt metadata ---
        meta_length = struct.unpack("<I", f.read(4))[0]
        meta_info = {}
        if meta_length > 0:
            meta_data = bytearray(f.read(meta_length))
            for i in range(len(meta_data)):
                meta_data[i] ^= 0x63
            # remove "163 key(Don't modify):" prefix, then base64 decode
            meta_data = base64.b64decode(meta_data[22:])
            crypto = AES.new(META_KEY, AES.MODE_ECB)
            meta_data = _unpad(crypto.decrypt(meta_data))
            # skip "music:" prefix
            meta_data = meta_data[6:]
            meta_info = json.loads(meta_data)

        # --- CRC and gap ---
        f.seek(4, 1)  # CRC32
        f.seek(5, 1)  # gap

        # --- Album image ---
        image_size = struct.unpack("<I", f.read(4))[0]
        image_data = f.read(image_size) if image_size > 0 else b""

        # --- Decrypt audio data ---
        key_box = _build_key_box(key_data)
        stream_box = _rc4_stream_box(key_box)
        audio_data = bytearray(f.read())

        for i in range(len(audio_data)):
            audio_data[i] ^= stream_box[i % 256]

    # Determine output format from metadata or audio header
    fmt = meta_info.get("format", "mp3")
    if not fmt:
        if audio_data[:4] == b"fLaC":
            fmt = "flac"
        else:
            fmt = "mp3"

    stem = input_path.stem
    out_dir = Path(output_dir) if output_dir else input_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    output_path = out_dir / f"{stem}.{fmt}"

    # Avoid overwriting
    if output_path.exists():
        print(f"  [跳过] 输出文件已存在: {output_path}")
        return None

    with open(output_path, "wb") as f:
        f.write(audio_data)

    # --- Write metadata tags ---
    try:
        _write_tags(output_path, fmt, meta_info, image_data)
    except Exception as e:
        print(f"  [警告] 写入元数据失败: {e}")

    return str(output_path)


def _write_tags(
    path: Path, fmt: str, meta: dict, image_data: bytes
) -> None:
    if not meta:
        return

    title = meta.get("musicName", "")
    artists = "/".join(a[0] if isinstance(a, list) else str(a) for a in meta.get("artist", []))
    album = meta.get("album", "")

    if fmt == "mp3":
        try:
            audio = MP3(path, ID3=ID3)
        except Exception:
            audio = MP3(path)
        if audio.tags is None:
            audio.add_tags()
        audio.tags.add(TIT2(encoding=3, text=title))
        audio.tags.add(TPE1(encoding=3, text=artists))
        audio.tags.add(TALB(encoding=3, text=album))
        if image_data:
            audio.tags.add(APIC(
                encoding=0,
                mime="image/jpeg",
                type=3,
                desc="Cover",
                data=image_data,
            ))
        audio.save()

    elif fmt == "flac":
        audio = FLAC(path)
        audio["title"] = title
        audio["artist"] = artists
        audio["album"] = album
        if image_data:
            from mutagen.flac import Picture
            pic = Picture()
            pic.type = 3
            pic.mime = "image/jpeg"
            pic.desc = "Cover"
            pic.data = image_data
            audio.add_picture(pic)
        audio.save()


def main():
    parser = argparse.ArgumentParser(
        description="将网易云音乐 .ncm 文件转换为 .mp3/.flac 文件",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""\
示例:
  python ncm2mp3.py song.ncm                  转换单个文件
  python ncm2mp3.py *.ncm                     批量转换当前目录所有 ncm 文件
  python ncm2mp3.py -d /path/to/ncm/          转换指定目录下所有 ncm 文件
  python ncm2mp3.py song.ncm -o ./output/     指定输出目录
""",
    )
    parser.add_argument(
        "files",
        nargs="*",
        help="要转换的 .ncm 文件路径（不提供则自动读取 input/ 目录）",
    )
    parser.add_argument(
        "-d", "--dir",
        help="转换指定目录下所有 .ncm 文件",
    )
    parser.add_argument(
        "-o", "--output",
        help=f"输出目录（默认: {DEFAULT_OUTPUT_DIR}）",
    )
    parser.add_argument(
        "-r", "--recursive",
        action="store_true",
        help="递归搜索子目录",
    )

    args = parser.parse_args()

    if args.output is None:
        args.output = str(DEFAULT_OUTPUT_DIR)

    ncm_files: list[str] = []

    if args.dir:
        pattern = "**/*.ncm" if args.recursive else "*.ncm"
        ncm_files.extend(str(p) for p in Path(args.dir).glob(pattern))

    if args.files:
        ncm_files.extend(args.files)

    if not ncm_files:
        DEFAULT_INPUT_DIR.mkdir(parents=True, exist_ok=True)
        ncm_files.extend(str(p) for p in DEFAULT_INPUT_DIR.glob("*.ncm"))

    if not ncm_files:
        print(f"未找到 .ncm 文件。请将文件放入 {DEFAULT_INPUT_DIR}/ 目录，或通过参数指定文件路径。\n")
        parser.print_help()
        sys.exit(1)

    print(f"找到 {len(ncm_files)} 个 NCM 文件待转换\n")

    success = 0
    failed = 0

    for filepath in ncm_files:
        print(f"[转换中] {filepath}")
        result = decrypt_ncm(filepath, args.output)
        if result:
            print(f"  [完成] -> {result}")
            success += 1
        else:
            failed += 1

    print(f"\n转换完成: 成功 {success}, 失败/跳过 {failed}")


if __name__ == "__main__":
    main()
