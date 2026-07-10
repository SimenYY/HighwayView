import asyncio
import uuid
from collections.abc import AsyncGenerator
from typing import Any
from unittest.mock import Mock

import pytest
from aio_pika import Channel
from aio_pika.abc import AbstractExchange, AbstractQueue
from aio_pika.pool import Pool
from aiokafka import AIOKafkaProducer
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from nats.aio.client import Client
from redis.asyncio import ConnectionPool
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from HighwayView.db.dependencies import get_db_session
from HighwayView.db.utils import create_database, drop_database
from HighwayView.services.kafka.lifespan import init_kafka, shutdown_kafka
from HighwayView.services.nats.lifespan import init_nats, shutdown_nats
from HighwayView.services.rabbit.lifespan import init_rabbit, shutdown_rabbit
from HighwayView.settings import settings
from HighwayView.web.application import get_app


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    """
    Backend for anyio pytest plugin.

    :return: backend name.
    """
    return "asyncio"


@pytest.fixture(scope="session")
async def _engine(anyio_backend: Any) -> AsyncGenerator[AsyncEngine]:
    """
    Create engine and databases.

    :yield: new engine.
    """
    from HighwayView.db.meta import meta
    from HighwayView.db.models import load_all_models

    load_all_models()

    await create_database()

    engine = create_async_engine(str(settings.db_url))
    async with engine.begin() as conn:
        await conn.run_sync(meta.create_all)

    try:
        yield engine
    finally:
        await engine.dispose()
        await drop_database()


@pytest.fixture
async def dbsession(
    _engine: AsyncEngine,
) -> AsyncGenerator[AsyncSession]:
    """
    Get session to database.

    Fixture that returns a SQLAlchemy session with a SAVEPOINT, and the rollback to it
    after the test completes.

    :param _engine: current engine.
    :yields: async session.
    """
    connection = await _engine.connect()
    trans = await connection.begin()

    session_maker = async_sessionmaker(
        connection,
        expire_on_commit=False,
    )
    session = session_maker()

    try:
        yield session
    finally:
        await session.close()
        await trans.rollback()
        await connection.close()


@pytest.fixture
async def test_rmq_pool() -> AsyncGenerator[Channel]:
    """
    Create rabbitMQ pool.

    :yield: channel pool.
    """
    app_mock = Mock()
    try:
        await init_rabbit(app_mock)
    except Exception:
        pytest.skip("RabbitMQ broker not available")
    yield app_mock.state.rmq_channel_pool
    await shutdown_rabbit(app_mock)


@pytest.fixture
async def test_exchange_name() -> str:
    """
    Name of an exchange to use in tests.

    :return: name of an exchange.
    """
    return uuid.uuid4().hex


@pytest.fixture
async def test_routing_key() -> str:
    """
    Name of routing key to use while binding test queue.

    :return: key string.
    """
    return uuid.uuid4().hex


@pytest.fixture
async def test_exchange(
    test_exchange_name: str,
    test_rmq_pool: Pool[Channel],
) -> AsyncGenerator[AbstractExchange]:
    """
    Creates test exchange.

    :param test_exchange_name: name of an exchange to create.
    :param test_rmq_pool: channel pool for rabbitmq.
    :yield: created exchange.
    """
    async with test_rmq_pool.acquire() as conn:
        exchange = await conn.declare_exchange(
            name=test_exchange_name,
            auto_delete=True,
        )
        yield exchange

        await exchange.delete(if_unused=False)


@pytest.fixture
async def test_queue(
    test_exchange: AbstractExchange,
    test_rmq_pool: Pool[Channel],
    test_routing_key: str,
) -> AsyncGenerator[AbstractQueue]:
    """
    Creates queue connected to exchange.

    :param test_exchange: exchange to bind queue to.
    :param test_rmq_pool: channel pool for rabbitmq.
    :param test_routing_key: routing key to use while binding.
    :yield: queue binded to test exchange.
    """
    async with test_rmq_pool.acquire() as conn:
        queue = await conn.declare_queue(name=uuid.uuid4().hex)
        await queue.bind(
            exchange=test_exchange,
            routing_key=test_routing_key,
        )
        yield queue

        await queue.delete(if_unused=False, if_empty=False)


@pytest.fixture
async def test_kafka_producer() -> AsyncGenerator[AIOKafkaProducer]:
    """
    Creates kafka's producer.

    :yields: kafka's producer.
    """
    app_mock = Mock()
    try:
        await init_kafka(app_mock)
    except Exception:
        pytest.skip("Kafka broker not available")
    yield app_mock.state.kafka_producer
    await shutdown_kafka(app_mock)


@pytest.fixture
async def test_nats() -> AsyncGenerator[Client]:
    """Creat test nats client."""
    app_mock = Mock()
    try:
        await init_nats(app_mock)
    except Exception:
        pytest.skip("NATS broker not available")
    yield app_mock.state.nats
    await shutdown_nats(app_mock)


@pytest.fixture
async def test_redis_pool() -> AsyncGenerator[ConnectionPool]:
    """
    Get instance of a fake redis.

    :yield: ConnectionPool instance.
    """
    pool = ConnectionPool.from_url(str(settings.redis_url))

    yield pool

    await pool.disconnect()


@pytest.fixture
def fastapi_app(
    dbsession: AsyncSession,
) -> FastAPI:
    """
    Fixture for creating FastAPI app.

    :return: fastapi app with mocked dependencies.
    """
    from HighwayView.iot.device_manager import DeviceManager

    application = get_app()
    application.dependency_overrides[get_db_session] = lambda: dbsession

    # Mock DeviceManager
    mock_manager = Mock(spec=DeviceManager)
    mock_manager.tasks = {}
    mock_manager.start_device = Mock(return_value=asyncio.sleep(0))
    mock_manager.stop_device = Mock(return_value=asyncio.sleep(0))
    mock_manager.get_status = Mock(return_value={"status": "stopped"})
    mock_manager.is_running = Mock(return_value=False)
    application.state.device_manager = mock_manager

    # 中间件可选 - 不强制依赖 Redis/RabbitMQ/Kafka/NATS
    return application


@pytest.fixture
async def client(
    fastapi_app: FastAPI, anyio_backend: Any
) -> AsyncGenerator[AsyncClient]:
    """
    Fixture that creates client for requesting server.

    :param fastapi_app: the application.
    :yield: client for the app.
    """
    async with AsyncClient(
        transport=ASGITransport(fastapi_app), base_url="http://test", timeout=2.0
    ) as ac:
        yield ac
