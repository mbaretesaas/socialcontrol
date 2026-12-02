import os
import json
import tempfile
import cv2
import numpy as np
import pytest
from socialcontrol.farm.template_engine import TemplateEngine

class TestTemplateEngine:

    @pytest.fixture(autouse=True)
    def setup_test_env(self):
        # Create a temp directory for templates and registry
        self.temp_dir = tempfile.TemporaryDirectory()
        self.registry_path = os.path.join(self.temp_dir.name, "template_registry.json")
        
        # Write empty registry
        with open(self.registry_path, "w") as f:
            json.dump({}, f)
            
        self.engine = TemplateEngine(registry_path=self.registry_path)
        
        # Create a mock screenshot image: 200x200 gray background
        self.screenshot_img = np.ones((200, 200, 3), dtype=np.uint8) * 128
        # Draw a distinctive dark pattern (e.g. a black square) at x=50, y=60, w=30, h=30
        cv2.rectangle(self.screenshot_img, (50, 60), (80, 90), (0, 0, 0), 2)
        # Draw a mock app logo pattern at x=120, y=20, w=20, h=20
        cv2.circle(self.screenshot_img, (130, 30), 10, (255, 0, 0), -1)
        
        self.screenshot_path = os.path.join(self.temp_dir.name, "screenshot.png")
        cv2.imwrite(self.screenshot_path, self.screenshot_img)
        
        # Create target template patterns (crops)
        self.square_template_path = os.path.join(self.temp_dir.name, "square.png")
        square_crop = self.screenshot_img[60:90, 50:80]
        cv2.imwrite(self.square_template_path, square_crop)
        
        self.logo_template_path = os.path.join(self.temp_dir.name, "logo.png")
        logo_crop = self.screenshot_img[20:40, 120:140]
        cv2.imwrite(self.logo_template_path, logo_crop)

        yield
        
        self.temp_dir.cleanup()

    def test_save_template_with_metadata(self):
        """Verify saving template writes the cropped image and registers metadata."""
        metadata = {
            "target_app": "instagram",
            "app_version": "v1.2",
            "resolution": "200x200",
            "element_type": "button_bet",
            "date_captured": "2026-06-23"
        }
        
        # Save a new template from screenshot
        output_name = "test_btn"
        success = self.engine.save_template_with_metadata(
            screenshot_path=self.screenshot_path,
            x=50, y=60, w=30, h=30,
            metadata=metadata,
            output_name=output_name
        )
        
        assert success is True
        
        # Check that file was created
        expected_img_path = os.path.join(os.path.dirname(self.registry_path), "test_btn.png")
        assert os.path.exists(expected_img_path)
        
        # Verify image dimensions
        saved_img = cv2.imread(expected_img_path)
        assert saved_img.shape == (30, 30, 3)
        
        # Check metadata registry
        with open(self.registry_path, "r") as f:
            registry = json.load(f)
            
        assert output_name in registry
        assert registry[output_name]["target_app"] == "instagram"
        assert registry[output_name]["app_version"] == "v1.2"
        assert registry[output_name]["element_type"] == "button_bet"

    def test_match_template_multiscale_exact(self):
        """Verify template matching finds exact crop at scale 1.0."""
        # First save template in registry
        metadata = {"target_app": "instagram", "app_version": "v1.2"}
        self.engine.save_template_with_metadata(
            self.screenshot_path, 50, 60, 30, 30, metadata, "square"
        )
        
        # Run matching
        result = self.engine.match_template_multiscale(self.screenshot_path, "square", scales=[1.0])
        
        assert result["found"] is True
        assert result["max_val"] > 0.95
        # The coordinates returned should be near the original crop (50, 60)
        assert abs(result["pt"][0] - 50) <= 2
        assert abs(result["pt"][1] - 60) <= 2

    def test_match_template_multiscale_resized(self):
        """Verify multiscale matching finds scaled template."""
        # Save exact template
        metadata = {"target_app": "instagram", "app_version": "v1.2"}
        self.engine.save_template_with_metadata(
            self.screenshot_path, 50, 60, 30, 30, metadata, "square"
        )
        
        # Resize screenshot to 1.1x scale
        resized_img = cv2.resize(self.screenshot_img, (0, 0), fx=1.1, fy=1.1, interpolation=cv2.INTER_CUBIC)
        resized_path = os.path.join(self.temp_dir.name, "screenshot_1.1.png")
        cv2.imwrite(resized_path, resized_img)
        
        # Match using multiple scales
        result = self.engine.match_template_multiscale(resized_path, "square", scales=[0.8, 0.9, 1.0, 1.1, 1.2])
        
        assert result["found"] is True
        assert result["max_val"] > 0.85
        assert result["scale_used"] == pytest.approx(1.1, abs=0.05)
        # At 1.1x scale, expected center/top-left should scale proportionally
        expected_x = int(50 * 1.1)
        expected_y = int(60 * 1.1)
        assert abs(result["pt"][0] - expected_x) <= 5
        assert abs(result["pt"][1] - expected_y) <= 5

    def test_calibrate_adaptive_threshold(self):
        """Verify calibration returns logo correlation score."""
        # Save logo in registry
        metadata = {"target_app": "instagram", "app_version": "v1.2"}
        self.engine.save_template_with_metadata(
            self.screenshot_path, 120, 20, 20, 20, metadata, "logo"
        )
        
        threshold = self.engine.calibrate_adaptive_threshold(self.screenshot_path, "logo")
        assert threshold > 0.90
        
        # Calibration with nonexistent logo should return fallback
        fallback = self.engine.calibrate_adaptive_threshold(self.screenshot_path, "nonexistent")
        assert fallback == 0.80 # Default fallback
