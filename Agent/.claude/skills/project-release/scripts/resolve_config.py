#!/usr/bin/env python3
"""Select the base or confirmed project and customer release configuration."""

import argparse
import json
import re
from pathlib import Path
from typing import Any


CONFIG_ROOT = Path(__file__).resolve().parents[2] / "configs"
CONFIG_SECTIONS = {"test", "copy", "obfuscate", "compile", "encrypt", "package"}


def config_id(value: str) -> str:
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value):
        raise argparse.ArgumentTypeError("配置标识须使用小写字母、数字或连字符")
    return value


def read_config(path: Path) -> dict[str, Any]:
    data: Any = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path} 必须是一个 JSON 对象")
    for section, settings in data.items():
        if section not in CONFIG_SECTIONS or not isinstance(settings, dict):
            raise ValueError(f"{path} 中的配置段无效：{section}")
    return data


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=config_id, required=True)
    parser.add_argument("--customer", type=config_id, required=True)
    parser.add_argument("--config", choices=("base", "project-customer"), default="base")
    args = parser.parse_args()

    selected_path: Path = CONFIG_ROOT / "base.json"
    if args.config == "project-customer":
        selected_path = CONFIG_ROOT / args.project / f"{args.customer}.json"
    try:
        settings: dict[str, Any] = read_config(selected_path)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    print(json.dumps(settings, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
