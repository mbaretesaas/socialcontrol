import os
import pytest
from unittest.mock import MagicMock

from socialcontrol.core.orchestrator.flow_engine import FlowEngine, FlowDefinition, FlowStep
from socialcontrol.desktop.widgets.flow_manager_widget import FlowManagerWidget


def test_flow_definition_to_dict_and_back():
    flow = FlowDefinition(
        flow_id="test_flow_01",
        name="Flujo de Prueba",
        description="Descripción de prueba",
        target_app="testapp",
        steps=[
            FlowStep("1", "SLEEP", target_value="0.1", description="Pausa"),
            FlowStep("2", "KEYEVENT", target_value="4", description="Atrás")
        ]
    )

    d = flow.to_dict()
    assert d["flow_id"] == "test_flow_01"
    assert len(d["steps"]) == 2

    reconstructed = FlowDefinition.from_dict(d)
    assert reconstructed.name == "Flujo de Prueba"
    assert reconstructed.steps[0].action_type == "SLEEP"


def test_flow_engine_save_load_list(tmp_path):
    mock_adb = MagicMock()
    engine = FlowEngine(mock_adb, flows_dir=str(tmp_path))

    flow = FlowDefinition(
        flow_id="demo_flow",
        name="Demo",
        description="Demo",
        target_app="instagram",
        steps=[FlowStep("1", "SLEEP", target_value="0.01")]
    )

    filepath = engine.save_flow(flow)
    assert os.path.exists(filepath)

    loaded = engine.load_flow("demo_flow")
    assert loaded is not None
    assert loaded.name == "Demo"

    all_flows = engine.list_flows()
    assert len(all_flows) == 1
    assert all_flows[0].flow_id == "demo_flow"


def test_flow_engine_execute_success(tmp_path):
    mock_adb = MagicMock()
    engine = FlowEngine(mock_adb, flows_dir=str(tmp_path))

    flow = FlowDefinition(
        flow_id="exec_test",
        name="Exec Test",
        description="",
        target_app="test",
        steps=[
            FlowStep("1", "SLEEP", target_value="0.01", description="Pausa corta"),
            FlowStep("2", "KEYEVENT", target_value="4", description="Tecla atrás")
        ]
    )

    res = engine.execute_flow(flow, "DEV_SERIAL_123")
    assert res.status == "SUCCESS"
    assert res.device_serial == "DEV_SERIAL_123"
    assert len(res.logs) >= 3
    mock_adb.send_keyevent.assert_called_with("DEV_SERIAL_123", 4)


def test_flow_manager_widget_init(qapp, tmp_path):
    mock_adb = MagicMock()
    mock_adb.get_devices.return_value = ["DEV_A", "DEV_B"]

    widget = FlowManagerWidget(mock_adb)
    assert widget.combo_devices.count() == 2
    assert widget.list_flows.count() >= 1


def test_flow_rejects_removed_actions():
    """Los pasos de rotación de red o limpieza automática de popups ya no existen."""
    with pytest.raises(ValueError):
        FlowDefinition.from_dict({"flow_id": "x", "steps": [{"step_id": "1", "action_type": "ROTATE_IP"}]})


def test_flow_blocks_credential_typing(tmp_path):
    """TYPE_TEXT con variables de credenciales se bloquea (sin automatización de login)."""
    mock_adb = MagicMock()
    engine = FlowEngine(mock_adb, flows_dir=str(tmp_path))
    flow = FlowDefinition(
        flow_id="cred", name="cred", description="", target_app="x",
        steps=[FlowStep("1", "TYPE_TEXT", target_selector="(10, 10)", target_value="{password}")],
    )
    res = engine.execute_flow(flow, "DEV")
    assert res.status == "FAILED"
    mock_adb.type_text.assert_not_called()


def test_flow_target_app_roundtrip():
    flow = FlowDefinition(flow_id="f", name="n", description="", target_app="tiktok")
    assert FlowDefinition.from_dict(flow.to_dict()).target_app == "tiktok"
