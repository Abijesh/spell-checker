"""macOS 14+ ScreenCaptureKit + Vision OCR, with local Harper linting."""
import threading, re
import objc
import Quartz as Q
import Vision as V
import ScreenCaptureKit as S
from Foundation import NSMakeRange
from harper import Linter, Dialect
from core import Word, check_lines


def await_callback(call):
    done = threading.Event()
    result = []
    def callback(value, error):
        result.append((value, error))
        done.set()
    call(callback)
    if not done.wait(12):
        raise RuntimeError('Screen capture timed out.')
    value, error = result[0]
    if error is not None or value is None:
        raise RuntimeError(str(error or 'No image returned.'))
    return value

class Engine:
    def __init__(self):
        self.linter = Linter(dialect=Dialect.BRITISH)

    def scan(self, screen, ignored, excluded):
        with objc.autorelease_pool():
            if not Q.CGPreflightScreenCaptureAccess():
                raise RuntimeError('Allow Screen Recording for Terminal/Python in System Settings, then restart.')
            display_id, w, h, scale = screen
            content = await_callback(lambda cb: S.SCShareableContent.getShareableContentExcludingDesktopWindows_onScreenWindowsOnly_completionHandler_(False, True, cb))
            display = next((d for d in content.displays() if d.displayID() == display_id), None)
            if display is None:
                raise RuntimeError('Display unavailable.')
            windows = [win for win in content.windows() if win.windowID() in excluded]
            filt = S.SCContentFilter.alloc().initWithDisplay_excludingWindows_(display, windows)
            cfg = S.SCStreamConfiguration.alloc().init()
            factor = min(scale, 3200 / max(w,h))
            cfg.setWidth_(round(w*factor)); cfg.setHeight_(round(h*factor))
            cfg.setShowsCursor_(False)
            img = await_callback(lambda cb: S.SCScreenshotManager.captureImageWithFilter_configuration_completionHandler_(filt,cfg,cb))
            req = V.VNRecognizeTextRequest.alloc().init()
            req.setRecognitionLevel_(V.VNRequestTextRecognitionLevelAccurate)
            req.setRecognitionLanguages_(['en-US'])
            # Correcting spelling during OCR would hide the mistakes we want to catch.
            req.setUsesLanguageCorrection_(False)
            handler = V.VNImageRequestHandler.alloc().initWithCGImage_options_(img,{})
            ok, err = handler.performRequests_error_([req], None)
            if not ok: raise RuntimeError(str(err))
            lines=[]
            for obs in req.results() or []:
                candidates=obs.topCandidates_(1)
                if not candidates: continue
                candidate=candidates[0]
                text=str(candidate.string())
                words=[]
                for match in re.finditer(r'\S+',text):
                    a=len(text[:match.start()].encode('utf-16-le'))//2
                    n=len(match.group().encode('utf-16-le'))//2
                    rect, error=candidate.boundingBoxForRange_error_(NSMakeRange(a,n),None)
                    if rect is None: continue
                    b=rect.boundingBox()
                    words.append(Word(match.group(),b.origin.x*w,(1-b.origin.y-b.size.height)*h,b.size.width*w,b.size.height*h))
                if words: lines.append(words)
            return check_lines(lines,self.linter,ignored)
