import re
from dataclasses import dataclass
import xml.etree.ElementTree as ET
from typing import Optional, Tuple, Dict, List
import structlog

logger = structlog.get_logger(__name__)


class UIHierarchyParser:
    """Parses Android uiautomator XML dumps to find UI elements deterministically

    by text, resource-id, class, or content-description, extracting exact screen tap coordinates.
    """

    @staticmethod
    def parse_bounds(bounds_str: str) -> Optional[Tuple[int, int, int, int]]:
        """Parses bounds string like '[100,200][300,400]' into (x1, y1, x2, y2)."""
        if not bounds_str:
            return None
        match = re.match(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", bounds_str)
        if match:
            return int(match.group(1)), int(match.group(2)), int(match.group(3)), int(match.group(4))
        return None

    @staticmethod
    def get_center(bounds: Tuple[int, int, int, int]) -> Tuple[int, int]:
        """Calculates center point (x, y) of bounds box."""
        x1, y1, x2, y2 = bounds
        return (x1 + x2) // 2, (y1 + y2) // 2

    @classmethod
    def find_element_by_keywords(cls, xml_content: str, keywords: List[str], target_classes: Optional[List[str]] = None) -> Optional[Dict]:
        """Finds the first node matching any keyword in text, resource-id, or content-desc."""
        if not isinstance(xml_content, str) or not xml_content.strip():
            return None

        try:
            root = ET.fromstring(xml_content)
        except Exception as e:
            logger.warn("hierarchy_xml_parse_error", error=str(e))
            return None

        keywords_lower = [k.lower() for k in keywords]

        for node in root.iter():
            node_text = (node.attrib.get("text") or "").lower()
            node_res = (node.attrib.get("resource-id") or "").lower()
            node_desc = (node.attrib.get("content-desc") or "").lower()
            node_class = node.attrib.get("class") or ""

            if target_classes and not any(tc in node_class for tc in target_classes):
                continue

            combined = f"{node_text} {node_res} {node_desc}"
            if any(kw in combined for kw in keywords_lower):
                bounds = cls.parse_bounds(node.attrib.get("bounds", ""))
                if bounds:
                    cx, cy = cls.get_center(bounds)
                    return {
                        "text": node.attrib.get("text"),
                        "resource_id": node.attrib.get("resource-id"),
                        "class": node_class,
                        "bounds": bounds,
                        "center": (cx, cy)
                    }
        return None

    @classmethod
    def find_login_fields(cls, xml_content: str) -> Optional[Dict[str, Tuple[int, int]]]:
        """Locates username input, password input, and login submit button from XML hierarchy."""
        if not isinstance(xml_content, str) or not xml_content.strip():
            return None

        try:
            root = ET.fromstring(xml_content)
        except Exception as e:
            logger.warn("hierarchy_xml_parse_error", error=str(e))
            return None

        username_kws = ["usuario", "user", "email", "e-mail", "cpf", "login", "cuenta", "phone", "celular"]
        password_kws = ["pass", "contra", "clave", "senha"]
        button_kws = ["entrar", "login", "iniciar", "ingresar", "acceder", "sign in"]

        username_node = None
        password_node = None
        login_button_node = None

        for node in root.iter():
            node_text = (node.attrib.get("text") or "").lower()
            node_res = (node.attrib.get("resource-id") or "").lower()
            node_desc = (node.attrib.get("content-desc") or "").lower()
            node_class = node.attrib.get("class") or ""
            password_attr = node.attrib.get("password") == "true"
            combined = f"{node_text} {node_res} {node_desc}"

            bounds = cls.parse_bounds(node.attrib.get("bounds", ""))
            if not bounds:
                continue

            cx, cy = cls.get_center(bounds)

            # Ignore browser URL address bar and search boxes
            if any(ignore_kw in combined for ignore_kw in ["url_bar", "omnibox", "search_box", "location_bar"]):
                continue

            # 1. Detect password field (highest accuracy: password attribute or class/keyword)
            if password_attr or ("password" in node_class.lower()) or any(kw in combined for kw in password_kws):
                if not password_node:
                    password_node = (cx, cy)
                continue

            # 2. Detect login button (button class/clickable with button keywords)
            if ("button" in node_class.lower() or node.attrib.get("clickable") == "true") and any(kw in combined for kw in button_kws):
                if not login_button_node:
                    login_button_node = (cx, cy)
                continue

            # 3. Detect username / email input field
            if ("edittext" in node_class.lower() or "input" in node_class.lower()) or any(kw in combined for kw in username_kws):
                if not username_node and not any(kw in combined for kw in password_kws):
                    username_node = (cx, cy)
                continue

        if username_node and password_node and login_button_node:
            return {
                "username": username_node,
                "password": password_node,
                "login_button": login_button_node
            }

        return None


@dataclass
class UIElementNode:
    """Flat representation of a single uiautomator XML node (used by Inspector and FlowEngine)."""

    element_id: str
    resource_id: str = ""
    class_name: str = ""
    text: str = ""
    bounds: Tuple[int, int, int, int] = (0, 0, 0, 0)
    package: str = ""
    content_desc: str = ""
    checkable: bool = False
    checked: bool = False
    clickable: bool = False
    enabled: bool = True
    focusable: bool = False
    focused: bool = False
    scrollable: bool = False
    long_clickable: bool = False
    password: bool = False
    selected: bool = False
    index: str = "0"
    full_xpath: str = ""

    @property
    def center_point(self) -> Tuple[int, int]:
        return UIHierarchyParser.get_center(self.bounds)

    @property
    def area(self) -> int:
        x1, y1, x2, y2 = self.bounds
        return max(0, x2 - x1) * max(0, y2 - y1)


def _node_from_attribs(element_id: str, attribs: Dict[str, str], bounds: Tuple[int, int, int, int], xpath: str) -> UIElementNode:
    def flag(name: str) -> bool:
        return attribs.get(name) == "true"

    return UIElementNode(
        element_id=element_id,
        resource_id=attribs.get("resource-id", ""),
        class_name=attribs.get("class", ""),
        text=attribs.get("text", ""),
        bounds=bounds,
        package=attribs.get("package", ""),
        content_desc=attribs.get("content-desc", ""),
        checkable=flag("checkable"),
        checked=flag("checked"),
        clickable=flag("clickable"),
        enabled=attribs.get("enabled") != "false",
        focusable=flag("focusable"),
        focused=flag("focused"),
        scrollable=flag("scrollable"),
        long_clickable=flag("long-clickable"),
        password=flag("password"),
        selected=flag("selected"),
        index=attribs.get("index", "0"),
        full_xpath=xpath,
    )


def parse_uiautomator_xml(xml_content: str) -> List[UIElementNode]:
    """Parses a uiautomator dump into a flat list of nodes with valid bounds, in document order.

    Each node carries its absolute XPath (e.g. /hierarchy/android.widget.FrameLayout[1]/...).
    Returns an empty list on malformed/empty XML instead of raising.
    """
    if not xml_content or "<" not in xml_content:
        return []
    start = xml_content.find("<?xml")
    if start < 0:
        start = xml_content.find("<hierarchy")
    if start > 0:
        xml_content = xml_content[start:]
    end = xml_content.rfind(">")
    xml_content = xml_content[: end + 1]
    try:
        root = ET.fromstring(xml_content)
    except ET.ParseError as e:
        logger.warning("uiautomator_xml_parse_error", err=str(e))
        return []

    nodes: List[UIElementNode] = []

    def walk(elem: ET.Element, path: str) -> None:
        counters: Dict[str, int] = {}
        for child in list(elem):
            tag = child.attrib.get("class") or child.tag
            counters[tag] = counters.get(tag, 0) + 1
            child_path = f"{path}/{tag}[{counters[tag]}]"
            bounds = UIHierarchyParser.parse_bounds(child.attrib.get("bounds", ""))
            if bounds:
                nodes.append(_node_from_attribs(str(len(nodes)), child.attrib, bounds, child_path))
            walk(child, child_path)

    walk(root, "/" + (root.tag or "hierarchy"))
    return nodes
