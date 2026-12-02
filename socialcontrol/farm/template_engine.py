import os
import json
import cv2
import structlog

logger = structlog.get_logger(__name__)


class TemplateEngine:
    """Computes scale-invariant template matching and handles template_registry.json."""

    def __init__(self, registry_path: str = None):
        if not registry_path:
            # Traverses up to find template_registry.json in adb directory
            base_dir = os.path.dirname(os.path.abspath(__file__))
            registry_path = os.path.join(base_dir, "template_registry.json")
            
        self.registry_path = os.path.abspath(registry_path)
        self.registry_dir = os.path.dirname(self.registry_path)
        
        if self.registry_dir:
            os.makedirs(self.registry_dir, exist_ok=True)
            
        self.load_registry()

    def load_registry(self):
        if os.path.exists(self.registry_path):
            try:
                with open(self.registry_path, "r") as f:
                    self.registry = json.load(f)
            except Exception as e:
                logger.error("failed_to_load_registry", path=self.registry_path, err=str(e))
                self.registry = {}
        else:
            self.registry = {}
            self.save_registry()

    def save_registry(self):
        try:
            with open(self.registry_path, "w") as f:
                json.dump(self.registry, f, indent=4)
        except Exception as e:
            logger.error("failed_to_save_registry", path=self.registry_path, err=str(e))

    def save_template_with_metadata(self, screenshot_path: str, x: int, y: int, w: int, h: int, metadata: dict, output_name: str) -> bool:
        """Crops a region from screenshot, saves it to template folder, and registers in JSON."""
        try:
            img = cv2.imread(screenshot_path)
            if img is None:
                logger.error("screenshot_not_found", path=screenshot_path)
                return False
                
            # Crop
            crop = img[y:y+h, x:x+w]
            if crop.size == 0:
                logger.error("invalid_crop_dimensions", x=x, y=y, w=w, h=h)
                return False
                
            template_filename = f"{output_name}.png"
            template_path = os.path.join(self.registry_dir, template_filename)
            
            # Save cropped image
            cv2.imwrite(template_path, crop)
            
            # Update registry metadata
            self.registry[output_name] = {
                "filename": template_filename,
                "target_app": metadata.get("target_app", "unknown"),
                "app_version": metadata.get("app_version", "unknown"),
                "resolution": metadata.get("resolution", f"{img.shape[1]}x{img.shape[0]}"),
                "element_type": metadata.get("element_type", "unknown"),
                "date_captured": metadata.get("date_captured", "unknown")
            }
            self.save_registry()
            
            logger.info("template_saved_successfully", name=output_name, path=template_path)
            return True
        except Exception as e:
            logger.error("template_save_failed", err=str(e))
            return False

    def match_template_multiscale(self, screenshot_path: str, template_name: str, scales: list = None) -> dict:
        """Matches template name against screenshot at multiple scales.
        
        Returns a dict: {found: bool, max_val: float, pt: (x, y), scale_used: float}
        """
        if scales is None:
            scales = [0.8, 0.9, 1.0, 1.1, 1.2]
            
        default_res = {"found": False, "max_val": 0.0, "pt": (0, 0), "scale_used": 1.0}
        
        # Load screenshot
        screenshot = cv2.imread(screenshot_path)
        if screenshot is None:
            logger.error("match_failed_screenshot_load", path=screenshot_path)
            return default_res
            
        # Get template details from registry
        if template_name not in self.registry:
            # Try to see if template file exists directly in registry dir
            template_path = os.path.join(self.registry_dir, f"{template_name}.png")
            if not os.path.exists(template_path):
                logger.error("template_not_found_in_registry", name=template_name)
                return default_res
        else:
            template_path = os.path.join(self.registry_dir, self.registry[template_name]["filename"])
            
        template = cv2.imread(template_path)
        if template is None:
            logger.error("match_failed_template_load", path=template_path)
            return default_res
            
        # Convert to Grayscale for template matching
        screenshot_gray = cv2.cvtColor(screenshot, cv2.COLOR_BGR2GRAY)
        template_gray = cv2.cvtColor(template, cv2.COLOR_BGR2GRAY)
        
        best_max_val = -1.0
        best_scale = 1.0
        best_pt = (0, 0)
        
        w_orig, h_orig = template_gray.shape[1], template_gray.shape[0]
        
        for scale in scales:
            w_scaled, h_scaled = int(w_orig * scale), int(h_orig * scale)
            
            # Ensure scaled template fits in screenshot
            if w_scaled <= 0 or h_scaled <= 0:
                continue
            if w_scaled > screenshot_gray.shape[1] or h_scaled > screenshot_gray.shape[0]:
                continue
                
            # Resize template
            template_resized = cv2.resize(template_gray, (w_scaled, h_scaled), interpolation=cv2.INTER_CUBIC)
            
            try:
                res = cv2.matchTemplate(screenshot_gray, template_resized, cv2.TM_CCOEFF_NORMED)
                _, max_val, _, max_loc = cv2.minMaxLoc(res)
                
                if max_val > best_max_val:
                    best_max_val = max_val
                    best_scale = scale
                    best_pt = max_loc
            except Exception as e:
                logger.debug("match_scale_error", scale=scale, err=str(e))
                
        # Adaptive/Default correlation threshold
        threshold = 0.80
        found = best_max_val >= threshold
        
        return {
            "found": found,
            "max_val": float(best_max_val),
            "pt": best_pt,
            "scale_used": float(best_scale)
        }

    def calibrate_adaptive_threshold(self, screenshot_path: str, reference_logo_name: str) -> float:
        """Calibrates threshold based on detection score of a reference logo in screenshot."""
        res = self.match_template_multiscale(screenshot_path, reference_logo_name)
        if res["found"] or res["max_val"] > 0.5:
            # Calibrate threshold to 90% of the reference matching value to allow small variances
            calibrated = max(0.60, min(0.95, res["max_val"] * 0.95))
            logger.info("adaptive_threshold_calibrated", logo=reference_logo_name, val=calibrated)
            return float(res["max_val"])
        logger.info("adaptive_threshold_fallback_used", logo=reference_logo_name)
        return 0.80
