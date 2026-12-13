"""Worker-owned OCR and grammar engine. No network calls."""
import asyncio
import hashlib
import math
from PIL import Image
from mss import mss
from core import Word, check_lines

class Engine:
    def __init__(self):
        from winrt.windows.media.ocr import OcrEngine
        from harper import Linter, Dialect
        languages = OcrEngine.available_recognizer_languages
        english = [x for x in languages if x.language_tag.lower().startswith('en')]
        if not english:
            raise RuntimeError('Install English Basic typing/OCR in Windows Language & region settings.')
        self.ocr = OcrEngine.try_create_from_language(english[0])
        if self.ocr is None:
            raise RuntimeError('Windows could not initialise English OCR.')
        self.maxdim = OcrEngine.max_image_dimension
        self.linter = Linter(dialect=Dialect.BRITISH)
        self.capture = mss()
        self.last_key = None
        self.last_issues = []
        self.loop = asyncio.new_event_loop()

    async def recognise(self, image, scale, offset_x=0, offset_y=0):
        from winrt.windows.graphics.imaging import SoftwareBitmap, BitmapPixelFormat
        from winrt.windows.storage.streams import DataWriter
        writer = DataWriter()
        writer.write_bytes(image.convert('RGBA').tobytes())
        bitmap = SoftwareBitmap(BitmapPixelFormat.RGBA8, image.width, image.height)
        bitmap.copy_from_buffer(writer.detach_buffer())
        try:
            result = await self.ocr.recognize_async(bitmap)
            lines = []
            for line in result.lines:
                words = []
                for word in line.words:
                    r = word.bounding_rect
                    words.append(Word(word.text, offset_x + r.x / scale, offset_y + r.y / scale, r.width / scale, r.height / scale))
                lines.append(words)
            return lines
        finally:
            bitmap.close()
            writer.close()

    def scan(self, cursor, ignored, force=False, region=None):
        # Scan the monitor under the cursor, not the entire virtual desktop.
        monitors = self.capture.monitors[1:]
        x, y = cursor
        monitor = next((m for m in monitors if m['left'] <= x < m['left'] + m['width'] and m['top'] <= y < m['top'] + m['height']), monitors[0])
        bounds = monitor
        if region is not None:
            left, top, width, height = region
            monitor = next((m for m in monitors if m['left'] <= left and m['top'] <= top
                            and left + width <= m['left'] + m['width']
                            and top + height <= m['top'] + m['height']), None)
            if monitor is None:
                raise ValueError('Select an area within one connected monitor.')
            bounds = dict(left=left, top=top, width=width, height=height)
        shot = self.capture.grab(bounds)
        raw = shot.bgra
        key = (tuple(monitor.items()), region, tuple(ignored), hashlib.blake2b(raw, digest_size=16).digest())
        if not force and key == self.last_key:
            return monitor, self.last_issues, True
        image = Image.frombytes('RGB', shot.size, raw, 'raw', 'BGRX')
        # Enlarge small glyphs before recognition. Bound the extra pixels on
        # desktop frames; never shrink a large frame just to meet this budget.
        scale = min(2.0, max(1.0, math.sqrt(5_000_000 / (image.width * image.height))),
                    self.maxdim / max(image.size))
        if scale != 1:
            image = image.resize(tuple(max(1, int(v * scale)) for v in image.size), Image.Resampling.LANCZOS)
        lines = self.loop.run_until_complete(self.recognise(
            image, scale, bounds['left'] - monitor['left'], bounds['top'] - monitor['top']))
        issues = check_lines(lines, self.linter, ignored, filter_small_text=region is None)
        self.last_key, self.last_issues = key, issues
        return monitor, issues, False

    def close(self):
        self.capture.close()
        self.loop.close()
