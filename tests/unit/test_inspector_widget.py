from unittest.mock import MagicMock
from PyQt6.QtGui import QPixmap
from socialcontrol.desktop.widgets.inspector_widget import AndroidInspectorWidget, InteractiveScreenLabel
from socialcontrol.farm.hierarchy_parser import UIElementNode


def test_inspector_widget_init(qapp):
    mock_adb = MagicMock()
    mock_adb.get_devices.return_value = ["SERIAL_TEST_01", "SERIAL_TEST_02"]

    inspector = AndroidInspectorWidget(mock_adb)
    assert inspector.combo_devices.count() == 2
    assert inspector.combo_devices.itemText(0) == "SERIAL_TEST_01"
    assert inspector.combo_devices.itemText(1) == "SERIAL_TEST_02"


def test_interactive_screen_label_element_selection(qapp):
    label = InteractiveScreenLabel()
    pixmap = QPixmap(1080, 1920)
    
    node = UIElementNode(
        element_id="0",
        resource_id="com.bet.app:id/btn_login",
        class_name="android.widget.Button",
        text="Ingresar",
        bounds=(100, 200, 300, 400),
        clickable=True,
        enabled=True,
        package="com.bet.app",
        content_desc=""
    )

    label.set_data(pixmap, [node])
    assert len(label.elements) == 1
    assert label.elements[0].text == "Ingresar"
    assert label.elements[0].center_point == (200, 300)


def test_inspector_widget_on_element_selected(qapp):
    mock_adb = MagicMock()
    mock_adb.get_devices.return_value = ["DEV01"]
    inspector = AndroidInspectorWidget(mock_adb)

    node = UIElementNode(
        element_id="1",
        resource_id="com.example:id/submit",
        class_name="android.widget.Button",
        text="Confirmar",
        bounds=(50, 50, 150, 150),
        clickable=True,
        enabled=True,
        package="com.example",
        content_desc=""
    )

    inspector._on_element_selected(node)
    assert inspector.table_attrs.item(8, 1).text() == "com.example:id/submit"
    assert inspector.table_attrs.item(7, 1).text() == "Confirmar"
    assert inspector.table_attrs.item(3, 1).text() == "android.widget.Button"


def test_inspector_widget_auto_recorder(qapp):
    mock_adb = MagicMock()
    inspector = AndroidInspectorWidget(mock_adb)

    # Enable recording mode
    inspector.toggle_recording()
    assert inspector.is_recording is True

    node1 = UIElementNode(
        element_id="1",
        resource_id="btn_login",
        class_name="android.widget.Button",
        text="Ingresar",
        bounds=(10, 10, 50, 50),
        clickable=True,
        enabled=True,
        package="com.app",
        content_desc=""
    )

    inspector._on_element_selected(node1)
    assert len(inspector.recorded_steps) == 1
    assert inspector.recorded_steps[0].action_type == "CLICK_ELEMENT"
    assert inspector.recorded_steps[0].target_selector == "btn_login"
    assert inspector.list_recorded_steps.count() == 1
