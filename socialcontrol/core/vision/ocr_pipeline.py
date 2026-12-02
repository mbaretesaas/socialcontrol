"""Tubería OCR de 3 niveles para leer texto en pantalla de apps sociales.

Nivel 1: Tesseract local · Nivel 2: EasyOCR (opcional) · Nivel 3: Gemini Vision (opcional).
Las dependencias de los niveles 2 y 3 son opcionales y se importan bajo demanda.
"""
import os

# Try to find and configure local Tesseract binary on Windows
tesseract_found = False
try:
    import pytesseract
    
    possible_paths = [
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe")
    ]
    
    import shutil
    if shutil.which("tesseract"):
        tesseract_found = True
    else:
        for path in possible_paths:
            if os.path.exists(path):
                pytesseract.pytesseract.tesseract_cmd = path
                tesseract_found = True
                break
except ImportError:
    pass

_easyocr_reader = None

def get_shared_reader():
    """Returns a globally cached EasyOCR Reader instance to avoid initialization delays."""
    global _easyocr_reader
    if _easyocr_reader is None:
        import easyocr
        _easyocr_reader = easyocr.Reader(['es', 'en'], gpu=False)
    return _easyocr_reader


class OCRPipeline:
    """Tubería OCR modular de 3 niveles (sin datos simulados de respaldo)."""
    
    @staticmethod
    def get_text_from_image(image_path: str, api_key: str = None, model_name: str = "gemini-1.5-flash", numeric_only: bool = False) -> str:
        """
        Runs the image through the 3 levels of OCR processing:
        Level 1: Tesseract (with grayscale and gaussian adaptive thresh preprocessing)
        Level 2: EasyOCR
        Level 3: Gemini Vision API via direct API calls
        """
        # ── LEVEL 1: Local Tesseract ──
        if tesseract_found:
            try:
                import cv2
                import pytesseract
                
                img = cv2.imread(image_path)
                if img is not None:
                    # 2x Resize
                    img_resized = cv2.resize(img, (0, 0), fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
                    # Grayscale
                    gray = cv2.cvtColor(img_resized, cv2.COLOR_BGR2GRAY)
                    # Adaptive Gaussian thresholding
                    processed = cv2.adaptiveThreshold(
                        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 11, 2
                    )
                    
                    if numeric_only:
                        config = "--psm 7 -c tessedit_char_whitelist=0123456789.,"
                    else:
                        config = "--psm 6"
                        
                    text = pytesseract.image_to_string(processed, config=config)
                    
                    data = pytesseract.image_to_data(processed, config=config, output_type=pytesseract.Output.DICT)
                    confidences = [int(c) for c in data['conf'] if c != -1]
                    avg_conf = sum(confidences) / len(confidences) / 100.0 if confidences else 0.0
                    
                    if text and text.strip() and avg_conf >= 0.4:
                        return text
            except Exception:
                pass
                
        # ── LEVEL 2: EasyOCR ──
        try:
            reader = get_shared_reader()
            results = reader.readtext(image_path, detail=1)
            text = "\n".join([r[1] for r in results])
            confidences = [r[2] for r in results]
            avg_conf = sum(confidences) / len(confidences) if confidences else 0.0
            
            if text and text.strip() and avg_conf >= 0.4:
                return text
        except Exception:
            pass
            
        # ── LEVEL 3: Gemini Vision API ──
        if api_key and api_key != "DEMO_KEY" and api_key.strip():
            try:
                import google.generativeai as genai
                from PIL import Image
                
                genai.configure(api_key=api_key)
                model = genai.GenerativeModel(model_name)
                
                img = Image.open(image_path)
                prompt = (
                    "Esta es una captura de pantalla de una aplicación móvil (por ejemplo una red social o una app "
                    "de mensajería). Lee y extrae todo el texto visible en la pantalla, respetando el orden de lectura "
                    "de arriba hacia abajo. Conserva números, menciones (@usuario), hashtags y emojis tal como aparecen. "
                    "Devuelve únicamente el texto extraído, sin añadir comentarios ni interpretaciones."
                )
                response = model.generate_content([img, prompt])
                if response.text and response.text.strip():
                    return response.text
            except Exception:
                pass
                
        raise RuntimeError("Todos los niveles de la tubería OCR fallaron. Sin texto disponible.")

    @staticmethod
    async def get_text_from_image_async(image_path: str, api_key: str = None, model_name: str = "gemini-1.5-flash", numeric_only: bool = False) -> str:
        """Async wrapper that offloads CPU-heavy OCR to a thread pool.

        This MUST be used from async coroutines to avoid blocking the
        qasync event loop (which freezes the entire PyQt6 GUI).
        """
        import asyncio
        return await asyncio.to_thread(
            OCRPipeline.get_text_from_image, image_path, api_key, model_name, numeric_only
        )

