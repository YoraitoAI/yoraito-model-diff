"""The yoraito-mcp pack: the same modeldiff_* tools served next to the other Yoraito tools."""

from importlib.metadata import entry_points
from pathlib import Path
from types import SimpleNamespace

import pytest

from yoraito_model_diff.mcp_server import add_tools, build_server, register

TOOLS = {
    "modeldiff_compare",
    "modeldiff_compare_folder",
    "modeldiff_summary",
    "modeldiff_impact",
    "modeldiff_export",
    "modeldiff_version",
    "modeldiff_rollback",
    "modeldiff_compare_sheets",
}


class Recorder:
    """The part of yoraito-mcp's pack server the registration uses."""

    def __init__(self) -> None:
        self.tools = {}
        self.skills = []

    def tool(self, **options):
        def decorate(fn):
            self.tools[options["name"]] = (options, fn)
            return fn

        return decorate

    def skill(self, source):
        self.skills.append(source)
        return "yoraito://skills/yoraito-model-diff"


def test_the_entry_point_loads_register():
    found = [ep for ep in entry_points(group="yoraito.mcp_packs") if ep.name == "modeldiff"]
    assert len(found) == 1
    assert found[0].load() is register


def test_register_adds_the_seven_tools_and_the_skill():
    server = Recorder()
    register(server, SimpleNamespace(contract=1, audit=None, log=None))
    assert set(server.tools) == TOOLS
    assert len(server.skills) == 1
    skill = Path(server.skills[0])
    assert skill.is_file()
    assert "name: yoraito-model-diff" in skill.read_text(encoding="utf-8")


def test_the_tools_keep_their_names_when_added():
    server = Recorder()
    add_tools(server)
    assert [options["name"] for options, _ in server.tools.values()] == [
        "modeldiff_compare", "modeldiff_compare_folder", "modeldiff_summary", "modeldiff_impact", "modeldiff_export",
        "modeldiff_version", "modeldiff_rollback", "modeldiff_compare_sheets",
    ]


def test_annotations_say_which_tools_write():
    server = Recorder()
    add_tools(server)
    read = server.tools["modeldiff_compare"][0]["annotations"]
    write = server.tools["modeldiff_export"][0]["annotations"]
    rollback = server.tools["modeldiff_rollback"][0]["annotations"]
    sheets = server.tools["modeldiff_compare_sheets"][0]["annotations"]
    assert read.read_only_hint is True and read.open_world_hint is False
    assert write.read_only_hint is False
    assert rollback.destructive_hint is True
    assert sheets.open_world_hint is True


@pytest.mark.asyncio
async def test_the_standalone_server_has_the_same_tools():
    tools = await build_server().list_tools()
    assert {tool.name for tool in tools} == TOOLS
