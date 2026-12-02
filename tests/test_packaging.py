"""插件打包清单测试：metadata / pyproject / 配置 schema 一致性与 4.30 适配项。

这些测试只读取文件，不依赖 AstrBot 或 PyYAML，可随单元测试套件直接运行。
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# AstrBot 4.30 插件市场推荐分类 ID（见官方开发文档“推荐的插件市场分类”）。
RECOMMENDED_CATEGORIES = {
    "utility",
    "ai_context",
    "entertainment",
    "game",
    "media",
    "productivity",
    "integration",
    "platform_adapter",
    "provider_adapter",
    "other",
}


def read_metadata() -> str:
    return (REPO_ROOT / "metadata.yaml").read_text(encoding="utf-8")


def top_level_scalars(text: str) -> dict[str, str]:
    """读取 YAML 顶层 ``key: value`` 标量（够用即可，避免测试依赖 PyYAML）。"""
    values: dict[str, str] = {}
    for line in text.splitlines():
        if not line or line[0].isspace() or line.startswith(("#", "-")):
            continue
        key, sep, value = line.partition(":")
        if not sep:
            continue
        value = value.strip()
        if value:
            values[key.strip()] = value.strip("\"'")
    return values


def section(text: str, key: str) -> str:
    """返回某个顶层 key 到下一个顶层 key 之间的文本。"""
    lines = text.splitlines()
    collected: list[str] = []
    inside = False
    for line in lines:
        if not line or line[0].isspace():
            if inside:
                collected.append(line)
            continue
        if inside:
            break
        if line.split(":", 1)[0].strip() == key:
            inside = True
    return "\n".join(collected)


class MetadataTest(unittest.TestCase):
    def test_required_fields_non_empty(self) -> None:
        meta = top_level_scalars(read_metadata())
        for field in ("name", "desc", "version", "author", "repo"):
            self.assertIn(field, meta, f"metadata.yaml 缺少 {field}")
            self.assertTrue(meta[field].strip(), f"metadata.yaml 的 {field} 不能为空")
        self.assertEqual(meta["name"], REPO_ROOT.name)
        self.assertRegex(meta["repo"], r"^https://github\.com/.+")

    def test_version_matches_pyproject(self) -> None:
        meta = top_level_scalars(read_metadata())
        pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        match = re.search(r'^version\s*=\s*"([^"]+)"', pyproject, re.MULTILINE)
        self.assertIsNotNone(match, "pyproject.toml 缺少 version")
        self.assertEqual(meta["version"], match.group(1))

    def test_category_and_links_for_astrbot_430(self) -> None:
        meta = top_level_scalars(read_metadata())
        self.assertIn(meta.get("category"), RECOMMENDED_CATEGORIES)

        links = section(read_metadata(), "links")
        self.assertIn("https://github.com/", links)
        for key in ("homepage", "issues"):
            self.assertRegex(links, rf"{key}:\s*\"?https://")

    def test_astrbot_version_specifier(self) -> None:
        meta = top_level_scalars(read_metadata())
        spec = meta.get("astrbot_version", "")
        self.assertTrue(spec.startswith((">=", "~=", "==")), spec)
        self.assertNotIn("v4", spec.split(",")[0])


class ConfigSchemaTest(unittest.TestCase):
    def load_schema(self) -> dict:
        raw = (REPO_ROOT / "_conf_schema.json").read_text(encoding="utf-8")
        return json.loads(raw)

    def test_every_field_declares_type(self) -> None:
        def walk(items: dict) -> None:
            for name, item in items.items():
                self.assertIn("type", item, f"配置项 {name} 缺少 type")
                if item["type"] == "object" and "items" in item:
                    walk(item["items"])
                if item["type"] == "template_list":
                    for template in item.get("templates", {}).values():
                        walk(template.get("items", {}))

        walk(self.load_schema())

    def test_query_password_is_masked(self) -> None:
        """4.28+ 支持 secret；密码字段必须在 WebUI 掩码显示。"""
        schema = self.load_schema()
        items = schema["server_entries"]["templates"]["ts_server"]["items"]
        self.assertIs(items["query_password"].get("secret"), True)


class EntryPointTest(unittest.TestCase):
    def test_no_deprecated_register_decorator(self) -> None:
        """AstrBot 3.5.19+ 自动识别 Star 子类，不应再使用已废弃的 @register。"""
        source = (REPO_ROOT / "main.py").read_text(encoding="utf-8")
        self.assertNotIn("@register(", source)
        self.assertNotIn("import Context, Star, register", source)


if __name__ == "__main__":
    unittest.main()
