"""Alias mapping tests for PipelineEngine.use_point_aliases.

These pin two historical bugs:
  1. "全部设备" 流转 (source_device_id=None) 时别名被静默禁用；
  2. 启用别名映射后，没有别名的点位被整段丢弃（应为原样透传）。
"""
import uuid
from typing import Any
from unittest.mock import AsyncMock

from sqlalchemy.ext.asyncio import AsyncSession

from HighwayView.db.models.iot import (
    DataPoint,
    Device,
    DeviceStatus,
    Pipeline,
    ProtocolType,
)
from HighwayView.iot.pipeline_engine import PipelineEngine


class _SessFactory:
    """Minimal async context manager wrapping a single session."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def __aenter__(self) -> AsyncSession:
        return self._session

    async def __aexit__(self, *exc: object) -> bool:
        return False


def _factory(session: AsyncSession):
    """Return a callable producing an async CM (engine calls session_factory())."""
    return lambda: _SessFactory(session)


async def _make_device(session: AsyncSession, name: str = "dev1") -> Device:
    dev = Device(
        id=uuid.uuid4().hex,
        name=name,
        protocol_type=ProtocolType.CMS_DIANMING,
        status=DeviceStatus.ONLINE,
        config={},
    )
    session.add(dev)
    await session.commit()
    await session.refresh(dev)
    return dev


async def _make_points(session: AsyncSession, device_id: str, specs) -> None:
    # specs: list of (name, alias_or_None)
    for name, alias in specs:
        mapping = {"alias": alias, "topic": ""} if alias else None
        dp = DataPoint(
            id=uuid.uuid4().hex,
            device_id=device_id,
            name=name,
            address=name,
            data_type="float",
            mapping=mapping,
        )
        session.add(dp)
    await session.commit()


async def _make_pipeline(
    session: AsyncSession,
    source_device_id: str | None,
    use_aliases: bool,
    point_mapping: dict | None = None,
) -> Pipeline:
    action: dict[str, Any] = {
        "type": "webhook",
        "url": "http://example.test/hook",
        "method": "POST",
    }
    if use_aliases:
        action["use_point_aliases"] = True
    if point_mapping:
        action["point_mapping"] = point_mapping
    p = Pipeline(
        id=uuid.uuid4().hex,
        name="pl",
        source_device_id=source_device_id,
        action=action,
        enabled=True,
    )
    session.add(p)
    await session.commit()
    await session.refresh(p)
    return p


def _captured_point_names(eng: PipelineEngine) -> list[str]:
    """Extract point names from _forward_webhook call args.

    新接口：_forward_webhook(action, device_id, points: dict) — 一次调用
    包含设备所有点位。提取 points dict 的 keys 即转发后的点位名。
    """
    names: list[str] = []
    for c in eng._forward_webhook.call_args_list:
        points = c.args[2]  # points: dict[str, Any]
        names.extend(points.keys())
    return names


async def test_alias_renames_and_passthrough(dbsession: AsyncSession) -> None:
    """指定设备 + 启用别名：有别名的改名，无别名的原样透传（不丢弃）。"""
    dev = await _make_device(dbsession)
    await _make_points(
        dbsession, dev.id,
        [("brightness", "Bright"), ("play_item", None)],
    )
    await _make_pipeline(dbsession, dev.id, use_aliases=True)

    eng = PipelineEngine(_factory(dbsession))
    eng._forward_webhook = AsyncMock()
    await eng.forward(dev.id, {"brightness": 80, "play_item": "x"})

    names = _captured_point_names(eng)
    assert "Bright" in names, f"别名未生效: {names}"
    assert "play_item" in names, f"无别名点位被丢弃: {names}"


async def test_alias_all_devices_not_silent(dbsession: AsyncSession) -> None:
    """全部设备 (source_device_id=None) + 启用别名：仍应按真实来源设备应用别名。"""
    dev = await _make_device(dbsession, name="devA")
    await _make_points(dbsession, dev.id, [("brightness", "Bright")])
    await _make_pipeline(dbsession, None, use_aliases=True)

    eng = PipelineEngine(_factory(dbsession))
    eng._forward_webhook = AsyncMock()
    await eng.forward(dev.id, {"brightness": 80})

    names = _captured_point_names(eng)
    assert "Bright" in names, f"全部设备流转别名被静默禁用: {names}"


async def test_explicit_point_mapping_whitelists(dbsession: AsyncSession) -> None:
    """仅显式 point_mapping：只有列出的点位被转发（白名单语义）。"""
    dev = await _make_device(dbsession)
    await _make_points(dbsession, dev.id, [("brightness", None), ("play_item", None)])
    await _make_pipeline(
        dbsession, dev.id, use_aliases=False,
        point_mapping={"brightness": "Bright"},
    )

    eng = PipelineEngine(_factory(dbsession))
    eng._forward_webhook = AsyncMock()
    await eng.forward(dev.id, {"brightness": 80, "play_item": "x"})

    names = _captured_point_names(eng)
    assert names == ["Bright"], f"显式映射白名单语义异常: {names}"
