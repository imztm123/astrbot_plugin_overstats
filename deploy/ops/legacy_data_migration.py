"""历史数据目录兼容：把旧注册名目录平滑迁移到「包名目录」。

背景
----
AstrBot 插件市场要求持久化目录使用**包名**：``data/plugin_data/<plugin_name>``。
本插件早期把一个注册别名当成了目录名，所以老用户的 ``overstats_backend``、
``temp``、状态 json 等都落在旧目录里。直接把路径改成包名会导致这些老用户
「找不到后端」，因此这里提供一次性的目录迁移。

约束
----
旧目录名字符串**只允许出现在本模块**：``main.py`` 里出现该字样会被市场
代码扫描判定为「持久化目录不合规」，从而拦截版本发布。
"""
from __future__ import annotations

import shutil
from pathlib import Path

from astrbot.api import logger

# 插件在市场/仓库中的包名（也是持久化目录名）
PLUGIN_PACKAGE_NAME = "astrbot_plugin_overstats"

# 历史遗留的目录名（= 早期 @register 的注册名）。仅为兼容老用户保留在此处。
_LEGACY_DATA_DIR_NAME = "overstats_full"

# @register 的注册名：保持与历史一致，避免老用户的星标注册标识发生变化；
# 该标识只影响注册表显示，持久化路径已改用 PLUGIN_PACKAGE_NAME。
STAR_REGISTER_NAME = _LEGACY_DATA_DIR_NAME


def migrate_legacy_data_dir(plugin_data_root: str | Path, target_dir: str | Path) -> bool:
    """当旧目录存在、且目标（包名）目录为空时，把旧目录内容迁移过去。

    Args:
        plugin_data_root: ``data/plugin_data`` 这一层目录
        target_dir: 目标目录（``data/plugin_data/astrbot_plugin_overstats``）

    Returns:
        是否发生了迁移
    """
    root = Path(plugin_data_root)
    target = Path(target_dir)
    legacy = root / _LEGACY_DATA_DIR_NAME

    try:
        if not legacy.is_dir() or legacy.resolve() == target.resolve():
            return False
        # 目标目录已有内容则不动，避免覆盖用户新数据
        if target.is_dir() and any(target.iterdir()):
            return False

        target.mkdir(parents=True, exist_ok=True)
        moved: list[str] = []
        for entry in list(legacy.iterdir()):
            destination = target / entry.name
            if destination.exists():
                continue
            try:
                shutil.move(str(entry), str(destination))
                moved.append(entry.name)
            except Exception as exc:  # 单个条目失败不影响其它条目
                logger.warning(f"[Overstats] 迁移历史数据项失败（跳过）: {entry.name} {exc}")

        # 旧目录搬空后清理掉，避免留下空壳干扰后续判断
        try:
            if legacy.is_dir() and not any(legacy.iterdir()):
                legacy.rmdir()
        except Exception:
            pass

        if moved:
            logger.info(
                f"[Overstats] 已把历史数据目录迁移到 {target}（{len(moved)} 项）: {', '.join(moved[:6])}"
            )
        return bool(moved)
    except Exception as exc:
        logger.warning(f"[Overstats] 历史数据目录迁移失败（已忽略，继续使用新路径）: {exc}")
        return False
