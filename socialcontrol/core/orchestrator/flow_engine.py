"""Motor de automatizaciones No-Code (recetas JSON) para la consola de granja.

Las automatizaciones las lanza un operador sobre UN dispositivo cada vez y solo
para mantenimiento o preparación de borradores en cuentas oficiales de clientes.
No se permiten pasos de rotación de red ni inyección de credenciales
(ver ``docs/COMPLIANCE.md``).
"""
import json
import os
import re
import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional, Tuple

import structlog

from socialcontrol.farm.hierarchy_parser import UIHierarchyParser

logger = structlog.get_logger(__name__)


SUPPORTED_ACTIONS = ("CLICK_ELEMENT", "TYPE_TEXT", "WAIT_EXPLICIT", "EXTRACT_TEXT", "KEYEVENT", "SLEEP")

# Variables cuyo uso en TYPE_TEXT está prohibido (automatización de inicio de sesión).
_CREDENTIAL_VAR_RE = re.compile(r"\{\s*(password|pass|pwd|contrase(ñ|n)a|clave|otp|pin)\s*\}", re.IGNORECASE)


@dataclass
class FlowStep:
    step_id: str
    action_type: str  # ver SUPPORTED_ACTIONS
    target_selector: str = ""  # resource-id, text keyword, or xpath
    target_value: str = ""     # text to type, keycode, or variable name
    timeout_s: float = 5.0
    optional: bool = False
    description: str = ""


@dataclass
class FlowDefinition:
    flow_id: str
    name: str
    description: str
    target_app: str = "general"
    steps: List[FlowStep] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: time.strftime("%Y-%m-%d %H:%M:%S"))

    def to_dict(self) -> dict:
        return {
            "flow_id": self.flow_id,
            "name": self.name,
            "description": self.description,
            "target_app": self.target_app,
            "created_at": self.created_at,
            "steps": [asdict(s) for s in self.steps]
        }

    @classmethod
    def from_dict(cls, data: dict) -> 'FlowDefinition':
        steps = [FlowStep(**s) for s in data.get("steps", [])]
        unsupported = [st.action_type for st in steps if st.action_type not in SUPPORTED_ACTIONS]
        if unsupported:
            raise ValueError(f"Acciones no soportadas en el flujo: {sorted(set(unsupported))}")
        return cls(
            flow_id=data.get("flow_id", str(uuid.uuid4())[:8]),
            name=data.get("name", "Nuevo Flujo"),
            description=data.get("description", ""),
            target_app=data.get("target_app", "general"),
            created_at=data.get("created_at", time.strftime("%Y-%m-%d %H:%M:%S")),
            steps=steps
        )


@dataclass
class FlowExecutionResult:
    execution_id: str
    flow_id: str
    flow_name: str
    device_serial: str
    status: str  # "SUCCESS", "FAILED", "RUNNING", "ABORTED"
    started_at: str
    finished_at: str = ""
    duration_s: float = 0.0
    extracted_vars: Dict[str, str] = field(default_factory=dict)
    logs: List[str] = field(default_factory=list)
    error_message: str = ""


class FlowEngine:
    """Executes No-Code workflow definitions (JSON recipes) on Android devices asynchronously/synchronously."""

    def __init__(self, adb_client, flows_dir: Optional[str] = None):
        self.adb = adb_client
        if flows_dir is None:
            from socialcontrol.core.paths import data_dir
            flows_dir = str(data_dir() / "workflows")
        self.flows_dir = os.path.abspath(flows_dir)
        os.makedirs(self.flows_dir, exist_ok=True)
        self.execution_history: List[FlowExecutionResult] = []

    def save_flow(self, flow: FlowDefinition) -> str:
        filepath = os.path.join(self.flows_dir, f"{flow.flow_id}.json")
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(flow.to_dict(), f, indent=2, ensure_ascii=False)
        return filepath

    def load_flow(self, flow_id: str) -> Optional[FlowDefinition]:
        filepath = os.path.join(self.flows_dir, f"{flow_id}.json")
        if not os.path.exists(filepath):
            return None
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
            return FlowDefinition.from_dict(data)
        except Exception as e:
            logger.error("failed_to_load_flow", flow_id=flow_id, err=str(e))
            return None

    def list_flows(self) -> List[FlowDefinition]:
        flows = []
        if not os.path.exists(self.flows_dir):
            return flows
        for fname in os.listdir(self.flows_dir):
            if fname.endswith(".json"):
                flow_id = fname[:-5]
                flow = self.load_flow(flow_id)
                if flow:
                    flows.append(flow)
        return flows

    def execute_flow(self, flow: FlowDefinition, device_serial: str, context_vars: Optional[Dict[str, str]] = None) -> FlowExecutionResult:
        exec_id = str(uuid.uuid4())[:8]
        start_time = time.time()
        started_at = time.strftime("%Y-%m-%d %H:%M:%S")

        result = FlowExecutionResult(
            execution_id=exec_id,
            flow_id=flow.flow_id,
            flow_name=flow.name,
            device_serial=device_serial,
            status="RUNNING",
            started_at=started_at,
            extracted_vars=context_vars.copy() if context_vars else {}
        )

        result.logs.append(f"[{started_at}] Iniciando flujo '{flow.name}' en dispositivo {device_serial}")

        try:
            for step in flow.steps:
                step_ok = self._execute_step(step, device_serial, result)
                if not step_ok and not step.optional:
                    result.status = "FAILED"
                    result.error_message = f"Paso obligatorio fallido: {step.description or step.action_type}"
                    result.logs.append(f"❌ ERROR: {result.error_message}")
                    break
            
            if result.status != "FAILED":
                result.status = "SUCCESS"
                result.logs.append("✅ Flujo completado exitosamente.")

        except Exception as e:
            result.status = "FAILED"
            result.error_message = str(e)
            result.logs.append(f"❌ Excepción durante la ejecución: {str(e)}")

        end_time = time.time()
        result.finished_at = time.strftime("%Y-%m-%d %H:%M:%S")
        result.duration_s = round(end_time - start_time, 2)
        
        self.execution_history.append(result)
        return result

    def _execute_step(self, step: FlowStep, device_serial: str, exec_res: FlowExecutionResult) -> bool:
        exec_res.logs.append(f"▶ Ejecutando: {step.description or step.action_type} (Selector: '{step.target_selector}')")
        
        if step.action_type not in SUPPORTED_ACTIONS:
            exec_res.logs.append(f"  -> Acción no soportada: {step.action_type}")
            return False

        if step.action_type == "TYPE_TEXT" and _CREDENTIAL_VAR_RE.search(step.target_value or ""):
            exec_res.logs.append("  -> Bloqueado: la automatización de credenciales está prohibida")
            return False

        # Sustituir variables de contexto en el valor (p. ej. {caption})
        val = step.target_value
        for var_k, var_v in exec_res.extracted_vars.items():
            val = val.replace(f"{{{var_k}}}", str(var_v))

        if step.action_type == "SLEEP":
            sleep_sec = float(val) if val else step.timeout_s
            time.sleep(sleep_sec)
            return True

        elif step.action_type == "KEYEVENT":
            keycode = int(val) if val.isdigit() else 4 # default BACK
            self.adb.send_keyevent(device_serial, keycode)
            return True

        elif step.action_type == "WAIT_EXPLICIT":
            start = time.time()
            found = False
            while time.time() - start < step.timeout_s:
                xml_dump = self._get_dump(device_serial)
                if xml_dump:
                    node = UIHierarchyParser.find_element_by_keywords(xml_dump, [step.target_selector])
                    if node:
                        found = True
                        break
                time.sleep(0.5)
            if not found:
                exec_res.logs.append(f"⚠️ Timeout ({step.timeout_s}s) esperando elemento '{step.target_selector}'")
            return found

        elif step.action_type == "CLICK_ELEMENT":
            # 1. XML Node Search first if selector contains keywords
            node = None
            if not step.target_selector.startswith("("):
                xml_dump = self._get_dump(device_serial)
                if xml_dump:
                    primary_sel = step.target_selector.split("|")[0].strip()
                    node = UIHierarchyParser.find_element_by_keywords(xml_dump, [primary_sel])
            
            if node and node.get("center"):
                cx, cy = node["center"]
                self.adb.click(device_serial, cx, cy)
                exec_res.logs.append(f"  -> Clic enviado a ({cx}, {cy}) para '{node.get('text') or step.target_selector}'")
                time.sleep(0.25)
                return True

            # 2. Fast Coordinate Fallback
            coords = self._parse_coords_fallback(step.target_selector)
            if coords:
                cx, cy = coords
                self.adb.click(device_serial, cx, cy)
                exec_res.logs.append(f"  -> Clic por coordenadas enviado a ({cx}, {cy})")
                time.sleep(0.25)
                return True
            else:
                exec_res.logs.append(f"  -> No se encontró el elemento '{step.target_selector}'")
                return False

        elif step.action_type == "TYPE_TEXT":
            coords = self._parse_coords_fallback(step.target_selector)
            if coords:
                cx, cy = coords
                self.adb.click(device_serial, cx, cy)
                time.sleep(0.2)
            else:
                xml_dump = self._get_dump(device_serial)
                if step.target_selector and xml_dump:
                    primary_sel = step.target_selector.split("|")[0].strip()
                    node = UIHierarchyParser.find_element_by_keywords(xml_dump, [primary_sel])
                    if node and node.get("center"):
                        cx, cy = node["center"]
                        self.adb.click(device_serial, cx, cy)
                        time.sleep(0.2)

            self.adb.type_text(device_serial, val)
            exec_res.logs.append(f"  -> Texto enviado: '{val}'")
            time.sleep(0.25)
            return True

        elif step.action_type == "EXTRACT_TEXT":
            xml_dump = self._get_dump(device_serial)
            if xml_dump:
                node = UIHierarchyParser.find_element_by_keywords(xml_dump, [step.target_selector])
                if node and node.get("text"):
                    var_name = val or step.target_selector
                    exec_res.extracted_vars[var_name] = node["text"]
                    exec_res.logs.append(f"  -> Variable '{var_name}' extraída: '{node['text']}'")
                    return True
            return False

        return False

    def _parse_coords_fallback(self, selector: str) -> Optional[Tuple[int, int]]:
        if not selector:
            return None
        m1 = re.search(r"\(?(\d+),\s*(\d+)\)?", selector)
        if m1:
            return int(m1.group(1)), int(m1.group(2))
        m2 = re.search(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", selector)
        if m2:
            x1, y1, x2, y2 = int(m2.group(1)), int(m2.group(2)), int(m2.group(3)), int(m2.group(4))
            return (x1 + x2) // 2, (y1 + y2) // 2
        return None

    def _get_dump(self, device_serial: str) -> Optional[str]:
        try:
            temp_xml = os.path.abspath("flow_dump_temp.xml")
            import subprocess
            cmd1 = [self.adb.adb_path, "-s", device_serial, "shell", "uiautomator", "dump", "/sdcard/flow_dump.xml"]
            subprocess.run(cmd1, capture_output=True, timeout=1.5)
            cmd2 = [self.adb.adb_path, "-s", device_serial, "pull", "/sdcard/flow_dump.xml", temp_xml]
            subprocess.run(cmd2, capture_output=True, timeout=1.5)
            
            if not os.path.exists(temp_xml) or os.path.getsize(temp_xml) == 0:
                cmd3 = [self.adb.adb_path, "-s", device_serial, "shell", "uiautomator", "dump", "/data/local/tmp/flow_dump.xml"]
                subprocess.run(cmd3, capture_output=True, timeout=1.5)
                cmd4 = [self.adb.adb_path, "-s", device_serial, "pull", "/data/local/tmp/flow_dump.xml", temp_xml]
                subprocess.run(cmd4, capture_output=True, timeout=1.5)

            if os.path.exists(temp_xml) and os.path.getsize(temp_xml) > 0:
                with open(temp_xml, "r", encoding="utf-8", errors="ignore") as f:
                    return f.read()
        except Exception as e:
            logger.warn("flow_dump_failed", err=str(e))
        return None
