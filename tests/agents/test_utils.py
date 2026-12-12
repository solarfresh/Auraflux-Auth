import pytest
from unittest.mock import Mock, patch, AsyncMock
from agents.utils import get_agent_response, get_embedding_response
from services.exceptions import EngineInitializationError

@pytest.mark.django_db
def test_get_agent_response_without_initialization():
    # Verify EngineInitializationError is raised when engine is not initialized
    from services.engine import AurafluxEngineSingleton
    AurafluxEngineSingleton()._initialized = False # Force uninitialized state

    with pytest.raises(EngineInitializationError):
        get_agent_response(
            type="default",
            config={
                "model": "gpt-4o",
                "provider": "openai",
                "temperature": 0.7,
                "max_tokens": 100
            },
            payload={
                "agent_name": "test_agent",
                "system_prompt": "You are a helpful assistant.",
                "agent_input_data": {"data": "test"},
                "prompt_template": "Test: {{data}}",
                "template_variables": {"data": "test"}
            }
        )

@pytest.mark.django_db
def test_get_embedding_response_without_initialization():
    # Verify EngineInitializationError is raised when engine is not initialized
    from services.engine import AurafluxEngineSingleton
    AurafluxEngineSingleton()._initialized = False # Force uninitialized state

    with pytest.raises(EngineInitializationError):
        get_embedding_response(
            name="test_embedding",
            type="default",
            config={
                "model": "text-embedding-3-small",
                "provider": "openai",
                "dimensions": 1536
            },
            payload={
                "input_text": "Test input"
            }
        )

@pytest.mark.django_db
def test_get_embedding_response_success_single():
    # Setup
    mock_engine = Mock()
    mock_engine.execute_embedding = AsyncMock(return_value={
        "status": "success",
        "result": [0.1, 0.2, 0.3]
    })
    with patch("agents.utils.get_auraflux_engine", return_value=mock_engine):
        # Call
        result = get_embedding_response(
            name="test_embedding",
            type="default",
            config={"model": "test", "provider": "openai"},
            payload={"input_text": "Hello Auraflux"}
        )

        # Assert
        assert result == [0.1, 0.2, 0.3]
        mock_engine.execute_embedding.assert_called_once()
        assert mock_engine.execute_embedding.call_args[1]["payload"]["input_text"] == "Hello Auraflux"

@pytest.mark.django_db
def test_get_embedding_response_success_batch():
    # Setup
    mock_engine = Mock()
    mock_engine.execute_embedding = AsyncMock(return_value={
        "status": "success",
        "result": [[0.1, 0.2], [0.3, 0.4]]
    })
    with patch("agents.utils.get_auraflux_engine", return_value=mock_engine):
        # Call
        result = get_embedding_response(
            name="test_embedding",
            type="default",
            config={"model": "test", "provider": "openai"},
            payload={"input_text": ["Doc 1", "Doc 2"], "use_batch": True}
        )

        # Assert
        assert result == [[0.1, 0.2], [0.3, 0.4]]
        mock_engine.execute_embedding.assert_called_once()
        assert mock_engine.execute_embedding.call_args[1]["payload"]["input_text"] == ["Doc 1", "Doc 2"]

@pytest.mark.django_db
def test_get_embedding_response_engine_failure():
    # Setup
    mock_engine = Mock()
    mock_engine.execute_embedding = AsyncMock(return_value={
        "status": "failed",
        "error": "Execution failed"
    })
    with patch("agents.utils.get_auraflux_engine", return_value=mock_engine):
        # Call & Assert
        with pytest.raises(RuntimeError, match="Execution failed"):
            get_embedding_response(
                name="test_embedding",
                type="default",
                config={"model": "test", "provider": "openai"},
                payload={"input_text": "test input"}
            )

def _mock_orchestrator(result):
    from unittest.mock import MagicMock
    orchestrator = MagicMock()
    orchestrator.execute = AsyncMock(return_value=result)
    impl = MagicMock()
    impl.orchestrator_class.return_value = orchestrator
    impl.strategy_class.return_value = MagicMock()
    impl.router_class.return_value = MagicMock()
    return impl


def _mock_agent_impl():
    from unittest.mock import MagicMock
    impl = MagicMock()
    impl.config_class.side_effect = lambda **kw: kw
    impl.build_agent.return_value = MagicMock()
    return impl


def test_get_orchestrator_response_happy_path():
    from agents.utils import get_orchestrator_response
    graph = {"nodes": [], "edges": []}
    with patch("agents.utils.get_client_manager", return_value=Mock()), \
         patch("agents.utils.AGENT_REGISTRY", {"A": _mock_agent_impl(), "B": _mock_agent_impl()}), \
         patch("agents.utils.ORCHESTRATOR_REGISTRY", {"forward_graph_query": _mock_orchestrator(graph)}):
        result = get_orchestrator_response(
            type="forward_graph_query",
            configs={"A": {"provider": "p", "model": "m"}, "B": {"provider": "p", "model": "m2"}},
            payload={"source_node": {}},
        )
    assert result == graph


def test_get_orchestrator_response_none_result():
    from agents.utils import get_orchestrator_response
    with patch("agents.utils.get_client_manager", return_value=Mock()), \
         patch("agents.utils.AGENT_REGISTRY", {"A": _mock_agent_impl()}), \
         patch("agents.utils.ORCHESTRATOR_REGISTRY", {"forward_graph_query": _mock_orchestrator(None)}):
        result = get_orchestrator_response(
            type="forward_graph_query",
            configs={"A": {"provider": "p", "model": "m"}},
            payload={},
        )
    assert result is None


def test_get_orchestrator_response_unknown_type_raises():
    from agents.utils import get_orchestrator_response
    with patch("agents.utils.get_client_manager", return_value=Mock()), \
         patch("agents.utils.AGENT_REGISTRY", {}), \
         patch("agents.utils.ORCHESTRATOR_REGISTRY", {}):
        with pytest.raises(KeyError):
            get_orchestrator_response(type="unknown", configs={}, payload={})
