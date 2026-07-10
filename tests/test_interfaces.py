"""测试设备接口 API"""

import pytest
from httpx import AsyncClient


@pytest.mark.anyio
async def test_list_interfaces(client: AsyncClient):
    """测试获取接口列表"""
    response = await client.get("/api/iot/interfaces")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) > 0

    # 验证返回的数据结构
    for item in data:
        assert "id" in item
        assert "name" in item
        assert "device_type" in item
        assert "transport" in item
        assert "description" in item
        assert "config_schema" in item
        assert "data_points" in item
        assert "source" in item
        assert item["source"] in ["highway_sdk", "legacy"]


@pytest.mark.anyio
async def test_interfaces_have_legacy_sources(client: AsyncClient):
    """测试接口列表包含 legacy 类型的接口"""
    response = await client.get("/api/iot/interfaces")
    data = response.json()

    legacy_interfaces = [i for i in data if i["source"] == "legacy"]
    assert len(legacy_interfaces) > 0, "应该至少有一个 legacy 类型的接口"

    # 验证 legacy 接口的基本属性
    for iface in legacy_interfaces:
        assert iface["id"]
        assert iface["name"]
        assert iface["transport"] in ["tcp", "udp", "http", "websocket"]


@pytest.mark.anyio
async def test_create_device_with_legacy_interface(client: AsyncClient):
    """测试使用 legacy 接口创建设备"""
    # 先获取接口列表
    interfaces_resp = await client.get("/api/iot/interfaces")
    interfaces = interfaces_resp.json()
    legacy_iface = next((i for i in interfaces if i["source"] == "legacy"), None)
    assert legacy_iface is not None

    # 创建设备
    device_data = {
        "name": "测试设备",
        "protocol_type": legacy_iface["id"],
        "config": {"host": "192.168.1.100", "port": 5000},
        "poll_interval": 5,
    }

    response = await client.post("/api/iot/devices", json=device_data)
    assert response.status_code in (200, 201)

    device = response.json()
    assert device["name"] == "测试设备"
    assert device["protocol_type"] == legacy_iface["id"]
    assert device["poll_interval"] == 5

    # 清理：删除设备
    await client.delete(f"/api/iot/devices/{device['id']}")


@pytest.mark.anyio
async def test_device_crud_operations(client: AsyncClient):
    """测试设备的完整 CRUD 操作"""
    # 1. 创建
    create_data = {
        "name": "CRUD测试设备",
        "protocol_type": "mqtt",
        "config": {"host": "localhost", "port": 1883},
        "poll_interval": 10,
    }

    create_resp = await client.post("/api/iot/devices", json=create_data)
    assert create_resp.status_code in (200, 201)
    device = create_resp.json()
    device_id = device["id"]

    # 2. 读取单个
    get_resp = await client.get(f"/api/iot/devices/{device_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["name"] == "CRUD测试设备"

    # 3. 读取列表
    list_resp = await client.get("/api/iot/devices")
    assert list_resp.status_code == 200
    devices = list_resp.json()
    assert any(d["id"] == device_id for d in devices)

    # 4. 更新
    update_data = {
        "name": "更新后的设备",
        "config": {"host": "192.168.1.200", "port": 1883},
        "poll_interval": 15,
    }
    update_resp = await client.put(f"/api/iot/devices/{device_id}", json=update_data)
    assert update_resp.status_code == 200
    assert update_resp.json()["name"] == "更新后的设备"
    assert update_resp.json()["poll_interval"] == 15

    # 5. 删除
    delete_resp = await client.delete(f"/api/iot/devices/{device_id}")
    assert delete_resp.status_code in (200, 204)

    # 验证删除成功
    verify_resp = await client.get(f"/api/iot/devices/{device_id}")
    assert verify_resp.status_code == 404


@pytest.mark.anyio
async def test_device_data_points(client: AsyncClient):
    """测试设备数据点自动发现"""
    # 创建设备
    device_data = {
        "name": "数据点测试设备",
        "protocol_type": "mqtt",
        "config": {"host": "localhost", "port": 1883},
        "poll_interval": 5,
    }

    create_resp = await client.post("/api/iot/devices", json=device_data)
    device = create_resp.json()
    device_id = device["id"]

    # 获取数据点
    points_resp = await client.get(f"/api/iot/devices/{device_id}/points")
    assert points_resp.status_code == 200
    points = points_resp.json()
    assert isinstance(points, list)

    # 清理
    await client.delete(f"/api/iot/devices/{device_id}")


@pytest.mark.anyio
async def test_device_start_stop(client: AsyncClient):
    """测试设备启动和停止"""
    # 创建设备
    device_data = {
        "name": "启停测试设备",
        "protocol_type": "mqtt",
        "config": {"host": "localhost", "port": 1883},
        "poll_interval": 5,
    }

    create_resp = await client.post("/api/iot/devices", json=device_data)
    device = create_resp.json()
    device_id = device["id"]

    # 启动设备
    start_resp = await client.post(f"/api/iot/devices/{device_id}/start")
    assert start_resp.status_code == 200
    assert start_resp.json()["status"] == "started"

    # 停止设备
    stop_resp = await client.post(f"/api/iot/devices/{device_id}/stop")
    assert stop_resp.status_code == 200
    assert stop_resp.json()["status"] == "stopped"

    # 清理
    await client.delete(f"/api/iot/devices/{device_id}")


@pytest.mark.anyio
async def test_device_ping(client: AsyncClient):
    """测试设备 ping 功能"""
    # 创建设备
    device_data = {
        "name": "Ping测试设备",
        "protocol_type": "mqtt",
        "config": {"host": "127.0.0.1", "port": 1883},
        "poll_interval": 5,
    }

    create_resp = await client.post("/api/iot/devices", json=device_data)
    assert create_resp.status_code in (200, 201)
    device = create_resp.json()
    device_id = device["id"]

    # Ping 设备
    ping_resp = await client.post(f"/api/iot/devices/{device_id}/ping")
    assert ping_resp.status_code == 200
    result = ping_resp.json()
    # 网络状态拆分为 IP 可达 + 端口开放双指标
    assert "ip_reachable" in result
    assert "port_open" in result
    assert isinstance(result["ip_reachable"], bool)
    assert isinstance(result["port_open"], bool)

    # 清理
    await client.delete(f"/api/iot/devices/{device_id}")


@pytest.mark.anyio
async def test_device_logs(client: AsyncClient):
    """测试设备日志查询"""
    # 获取日志列表
    logs_resp = await client.get("/api/iot/logs/device")
    assert logs_resp.status_code == 200
    logs = logs_resp.json()
    assert isinstance(logs, list)

    # 测试分页
    logs_resp_paged = await client.get("/api/iot/logs/device?limit=10&offset=0")
    assert logs_resp_paged.status_code == 200
    paged_logs = logs_resp_paged.json()
    assert len(paged_logs) <= 10


@pytest.mark.anyio
async def test_device_copy(client: AsyncClient):
    """测试设备复制功能"""
    # 创建原设备
    original_data = {
        "name": "原设备",
        "protocol_type": "mqtt",
        "config": {"host": "192.168.1.100", "port": 5000},
        "poll_interval": 5,
    }

    create_resp = await client.post("/api/iot/devices", json=original_data)
    original = create_resp.json()

    # 复制设备
    copy_data = {
        "name": "复制设备",
        "protocol_type": original["protocol_type"],
        "config": original["config"],
        "poll_interval": original["poll_interval"],
    }

    copy_resp = await client.post("/api/iot/devices", json=copy_data)
    assert copy_resp.status_code in (200, 201)
    copied = copy_resp.json()

    assert copied["name"] == "复制设备"
    assert copied["protocol_type"] == original["protocol_type"]
    assert copied["config"] == original["config"]
    assert copied["poll_interval"] == original["poll_interval"]
    assert copied["id"] != original["id"]

    # 清理
    await client.delete(f"/api/iot/devices/{original['id']}")
    await client.delete(f"/api/iot/devices/{copied['id']}")
