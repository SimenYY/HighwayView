"""HighwaySDK 集成示例

展示如何使用新的 HighwaySDKDriver 同时支持拉模式和推模式设备。
"""

import asyncio
from typing import Any

from HighwayView.db.models.iot import DeviceStatus
from HighwayView.drivers.highway_sdk import HighwaySDKDriver


async def example_pull_mode() -> None:
    """示例：拉模式设备（如电明 CMS）。

    拉模式设备特点：
    - 平台主动调用 device.get_xxx() 获取数据
    - 设备被动响应请求
    - 大多数 CMS 设备都是这种模式
    """
    print("\n=== 拉模式示例 ===")

    # 创建驱动实例
    driver = HighwaySDKDriver(
        vendor="dianming",  # 厂商名称
        host="192.168.1.100",
        port=6000,
        config={"timeout": 5.0},
    )

    # 连接设备
    if await driver.connect():
        print(f"✓ 设备已连接: {driver._host}:{driver._port}")
        print(f"  模式: {'推模式' if driver.push_mode else '拉模式'}")
        print(f"  可用读取方法: {driver._read_methods}")

        # 拉模式：主动轮询数据
        if not driver.push_mode:
            # 读取单个采集任务（返回扁平化键值对）
            brightness_data = await driver.read("brightness")
            print(f"  亮度数据: {brightness_data}")

            play_item_data = await driver.read("play_item")
            print(f"  当前播放项数据: {play_item_data}")

            # 批量轮询所有采集任务（扁平化合并）
            all_data = await driver.poll_all_points()
            print(f"  所有数据（扁平化）: {all_data}")

        # 写操作（控制设备）
        success = await driver.write("brightness", 80)
        print(f"  设置亮度 80%: {'成功' if success else '失败'}")

        # 断开连接
        await driver.disconnect()
        print("✓ 设备已断开")
    else:
        print("✗ 连接失败")


async def example_push_mode() -> None:
    """示例：推模式设备。

    推模式设备特点：
    - 设备主动发送数据
    - 平台被动接收
    - 需要设置数据回调
    - 某些智能设备会主动上报状态变化
    """
    print("\n=== 推模式示例 ===")

    # 创建驱动实例
    driver = HighwaySDKDriver(
        vendor="some_push_vendor",
        host="192.168.1.101",
        port=6001,
    )

    # 设置数据回调（在连接前设置）
    def on_data_received(data: dict[str, Any]) -> None:
        print(f"  收到设备推送数据: {data}")

    driver.set_data_callback(on_data_received)

    # 连接设备
    if await driver.connect():
        print("✓ 设备已连接")
        print(f"  模式: {'推模式' if driver.push_mode else '拉模式'}")

        if driver.push_mode:
            print("  设备将主动推送数据，等待中...")
            # 推模式下，数据会通过回调自动接收
            # 可以读取缓存的最新数据
            await asyncio.sleep(5)  # 等待设备推送数据

            cached_data = await driver.read("brightness")
            print(f"  缓存的亮度数据: {cached_data}")

        # 断开连接
        await driver.disconnect()
        print("✓ 设备已断开")
    else:
        print("✗ 连接失败")


async def example_device_task_integration() -> None:
    """示例：与 DeviceTask 集成。

    展示如何在 DeviceTask 中使用 HighwaySDKDriver。
    """
    print("\n=== DeviceTask 集成示例 ===")

    from HighwayView.iot.task import DeviceTask

    # 创建驱动
    driver = HighwaySDKDriver(
        vendor="dianming",
        host="192.168.1.100",
        port=6000,
    )

    # 创建 DeviceTask
    task = DeviceTask(
        device_id="device_001",
        driver=driver,
        poll_interval=10,  # 每 10 秒轮询一次
        status_callback=on_status_change,
        data_callback=on_device_data,
    )

    # 启动任务
    await task.start()
    print("✓ 设备任务已启动")

    # 运行一段时间
    await asyncio.sleep(30)

    # 写操作（通过任务队列）
    success = await task.write("brightness", 70)
    print(f"  写入亮度: {'成功' if success else '失败'}")

    # 停止任务
    await task.stop()
    print("✓ 设备任务已停止")


async def on_status_change(device_id: str, status: DeviceStatus) -> None:
    """状态变化回调。"""
    print(f"  设备 {device_id} 状态变化: {status}")


async def on_device_data(device_id: str, data: dict[str, Any]) -> None:
    """设备数据回调。"""
    print(f"  设备 {device_id} 数据: {data}")


async def example_vendor_discovery() -> None:
    """示例：厂商发现。

    展示如何动态发现可用的厂商和设备类型。
    """
    print("\n=== 厂商发现示例 ===")

    from highway_sdk.vendors.registry import registry

    # 列出所有已注册厂商
    vendors = registry.list()
    print(f"  已注册厂商数量: {len(vendors)}")

    for metadata in vendors:
        print(f"  - {metadata.name}: {metadata.display_name}")
        print(f"    设备类型: {metadata.device_type}")
        print(f"    描述: {metadata.description}")

        # 创建设备实例（不连接）
        device = registry.create_device(metadata.name, host="192.168.1.100", port=6000)
        print(f"    设备类: {device.__class__.__name__}")

        # 检查设备支持的方法
        methods = [m for m in dir(device) if m.startswith("get_")]
        print(f"    支持的方法: {methods}")


async def main() -> None:
    """运行所有示例。"""
    print("=" * 60)
    print("HighwaySDK 集成示例")
    print("=" * 60)

    # 1. 厂商发现
    await example_vendor_discovery()

    # 2. 拉模式示例
    # await example_pull_mode()  # 需要真实设备

    # 3. 推模式示例
    # await example_push_mode()  # 需要真实设备

    # 4. DeviceTask 集成
    # await example_device_task_integration()  # 需要真实设备

    print("\n" + "=" * 60)
    print("示例完成")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
