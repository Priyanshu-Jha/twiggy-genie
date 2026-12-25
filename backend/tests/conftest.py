import anyio
import pytest
from app.mcp_server import mcp


@pytest.fixture(autouse=True)
def reset_mcp_session_manager():
    manager = mcp.session_manager
    manager._has_started = False
    manager._run_lock = anyio.Lock()
    manager._task_group = None
    yield
