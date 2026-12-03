#!/usr/bin/env python3
import argparse
import shutil
import subprocess
import sys
from pathlib import Path

DEFAULT_AX = r"C:\Program Files\WIBU-SYSTEMS\AxProtector\Devkit\bin\AxProtector.exe"
DEFAULT_ARGS = [
    "-x", "-kcm", "-f6002847", "-p1", "-cf0", "-d:6.20", "-fw:3.00",
    "-sln", "-nn", "-cav", "-cas100", "-wu0", "-we0", "-eac", "-eec",
    "-eusc1", "-emc", "-car30,3", "-v", "-cag17", "-#",
]


def parse_args():
    parser = argparse.ArgumentParser(
        description="Recursively protect all .so files under a directory with WIBU AxProtector, "
                    "and copy all non-.so files to the output directory."
    )
    parser.add_argument("--src_root", help="Root directory containing .so files.",
                        default=r'E:\Projects\BlueprintAI\Code\python\BlueprintAI2\server_release_obfuscated_so'
                        )
    parser.add_argument(
        "--output_root",
        default=None,
        help="Output root directory. Default: <src_root>/protected",
    )
    parser.add_argument("--ax", default=DEFAULT_AX, help="Path to AxProtector.exe")
    parser.add_argument(
        "--pause",
        action="store_true",
        help="Wait for Enter before exiting, similar to batch pause.",
    )
    return parser.parse_args()


def main():
    args = parse_args()

    src_root = Path(args.src_root).expanduser().resolve()
    if not src_root.is_dir():
        print(f"[ERROR] Source directory not found: {args.src_root}")
        return 1

    out_root = (
        Path(args.output_root).expanduser().resolve()
        if args.output_root
        else src_root.parent / f"{src_root.name}_protected"
    )
    out_root.mkdir(parents=True, exist_ok=True)

    ax = Path(args.ax)
    if not ax.is_file():
        print(f"[ERROR] AxProtector.exe not found: {ax}")
        return 1

    all_files = sorted(p for p in src_root.rglob("*") if p.is_file())
    total = ok = fail = copied = copy_fail = 0
    failed_paths = []
    failed_copies = []

    print(f"Source: {src_root}")
    print(f"Output: {out_root}")
    print()

    for in_path in all_files:
        rel_path = in_path.relative_to(src_root)
        out_path = out_root / rel_path
        out_path.parent.mkdir(parents=True, exist_ok=True)

        if in_path.suffix.lower() == ".so":
            # .so 文件：用 AxProtector 加密
            total += 1
            print(f"[AX] {in_path}")
            print(f"     -> {out_path}")

            cmd = [str(ax), *DEFAULT_ARGS, f"-o:{out_path}", str(in_path)]
            try:
                completed = subprocess.run(cmd, check=False)
                rc = completed.returncode
            except Exception as exc:
                print(f"[ERROR] Failed to start AxProtector: {exc}")
                rc = 1

            if rc == 0:
                ok += 1
            else:
                fail += 1
                failed_paths.append(str(in_path))
                print(f"[ERROR] Failed with code {rc}: {in_path}")
        else:
            # 非 .so 文件：直接复制
            print(f"[COPY] {in_path}")
            print(f"       -> {out_path}")
            try:
                shutil.copy2(in_path, out_path)
                copied += 1
            except Exception as exc:
                copy_fail += 1
                failed_copies.append(str(in_path))
                print(f"[ERROR] Failed to copy: {exc}")

    if total == 0:
        print("No .so files found.")

    print()
    print(f"Done. .so files: Total={total} OK={ok} Failed={fail} | "
          f"Other files: Copied={copied} CopyFailed={copy_fail}")

    if failed_paths:
        print("Failed .so files:")
        for failed_path in failed_paths:
            print(f"  {failed_path}")

    if failed_copies:
        print("Failed copies:")
        for failed_copy in failed_copies:
            print(f"  {failed_copy}")

    if args.pause:
        try:
            input("Press Enter to exit...")
        except EOFError:
            pass

    return fail + copy_fail


if __name__ == "__main__":
    sys.exit(main())