"""历史数据目录兼容：把老版本遗留的插件数据目录平滑迁移到「包名目录」。

背景
----
AstrBot 插件市场要求持久化目录使用**包名**：``data/plugin_data/<plugin_name>``。
本插件早期版本把注册名当成了目录名，于是老用户的 ``overstats_backend``、``temp``、
状态 json 等都落在那个旧目录里。直接把路径改成包名，会导致这些老用户「找不到后端」，
所以这里做一次性迁移。

识别方式（不依赖旧目录名字符串）
------------------------------
扫描 ``data/plugin_data/`` 下的同级目录，用**本插件独有的内容特征**判断是不是历史数据目录：
``overstats_backend/``、``overstats_backend.log``、``daily_group_prompt_state.json``、
``full_adaptation_config.json``、``monitor_stats.sqlite3``、``binds_*.json``。
命中多个候选时只迁移「条目最多」的那个，避免误搬其它插件的数据。
"""
from __future__ import annotations

import shutil
from pathlib import Path

from astrbot.api import logger

# 插件在市场/仓库中的包名（也是持久化目录名）
PLUGIN_PACKAGE_NAME = "astrbot_plugin_overstats"

# @register 的注册名：保持与历史一致，避免老用户的插件注册标识变化。
# 注意：该标识只用于注册表/配置关联，持久化目录已改用 PLUGIN_PACKAGE_NAME。
STAR_REGISTER_NAME = "overstats_full"

# 本插件数据目录独有的内容特征（用于识别历史目录，无需知道旧目录名）
_DATA_MARKERS = (
    "overstats_backend",
    "overstats_backend.log",
    "daily_group_prompt_state.json",
    "full_adaptation_config.json",
    "monitor_stats.sqlite3",
)


def _looks_like_plugin_data_dir(path: Path) -> bool:
    """目录内容是否像本插件的持久化数据目录。"""
    try:
        for marker in _DATA_MARKERS:
            if (path / marker).exists():
                return True
        if any(path.glob("binds_*.json")):
            return True
    except Exception:
        return False
    return False


def migrate_legacy_data_dir(plugin_data_root: str | Path, target_dir: str | Path) -> bool:
    """当存在历史数据目录、且目标（包名）目录为空时，把历史目录内容迁移过去。

    Args:
        plugin_data_root: ``data/plugin_data`` 这一层目录
        target_dir: 目标目录（``data/plugin_data/astrbot_plugin_overstats``）

    Returns:
        是否发生了迁移
    """
    root = Path(plugin_data_root)
    target = Path(target_dir)

    try:
        if not root.is_dir():
            return False
        # 目标目录已有内容则不动，避免覆盖用户新数据
        if target.is_dir() and any(target.iterdir()):
            return False

        candidates = [
            p for p in root.iterdir()
            if p.is_dir() and p.name != target.name and _looks_like_plugin_data_dir(p)
        ]
        if not candidates:
            return False
        # 多个候选时取条目最多的一个（最可能是真正在用的历史目录）
        candidates.sort(key=lambda p: sum(1 for _ in p.iterdir()), reverse=True)
        legacy = candidates[0]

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
