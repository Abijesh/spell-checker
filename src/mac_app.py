"""Native macOS floating widget and click-through screen annotations."""
import sys, queue, threading, time, json
from pathlib import Path
import objc
import AppKit as A
import Quartz as Q
from Foundation import NSObject, NSTimer
from PyObjCTools import AppHelper

CONFIG=Path.home()/'Library'/'Application Support'/'SpellChecker'/'settings.json'

def color(r,g,b,a=1): return A.NSColor.colorWithCalibratedRed_green_blue_alpha_(r,g,b,a)

class OverlayView(A.NSView):
    def isFlipped(self): return True
    def drawRect_(self, rect):
        for issue in getattr(self,'issues',[]):
            tint=color(.9,.19,.24) if issue.kind=='spelling' else color(.15,.42,.94)
            tint.setStroke()
            for x,y,w,h in issue.boxes:
                path=A.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(A.NSMakeRect(x-2,y-2,w+4,h+4),3,3)
                path.setLineWidth_(2); path.stroke()
            x,y,w,h=issue.boxes[-1]
            label=str(issue.suggestion or issue.message)[:64]
            attrs={A.NSFontAttributeName:A.NSFont.boldSystemFontOfSize_(11),A.NSForegroundColorAttributeName:A.NSColor.whiteColor()}
            from Foundation import NSAttributedString
            string=NSAttributedString.alloc().initWithString_attributes_(label,attrs)
            size=string.size(); width=self.bounds().size.width; height=self.bounds().size.height
            lx=max(0,min(x,width-size.width-12)); ly=y+h+6
            if ly+size.height+8>height: ly=max(0,y-size.height-9)
            tint.setFill()
            A.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(A.NSMakeRect(lx,ly,size.width+12,size.height+8),4,4).fill()
            string.drawAtPoint_(A.NSMakePoint(lx+6,ly+4))

class Controller(NSObject):
    def applicationDidFinishLaunching_(self, notice):
        self.live=False; self.busy=False; self.generation=0; self.next_at=0; self.count=0
        self.events=queue.Queue(); self.jobs=queue.Queue(); self.interval=3; self.ignored=[]
        try:
            settings=json.loads(CONFIG.read_text()); self.ignored=settings.get('ignored',[]); self.interval=max(1,min(10,float(settings.get('interval',3))))
        except (OSError,ValueError,TypeError): pass
        screen=A.NSScreen.mainScreen(); f=screen.visibleFrame()
        rect=A.NSMakeRect(f.origin.x+(f.size.width-310)/2,f.origin.y+20,310,44)
        self.pill=A.NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(rect,A.NSWindowStyleMaskBorderless,A.NSBackingStoreBuffered,False)
        self.pill.setOpaque_(False); self.pill.setBackgroundColor_(A.NSColor.clearColor()); self.pill.setHasShadow_(True)
        self.pill.setLevel_(A.NSFloatingWindowLevel); self.pill.setHidesOnDeactivate_(False); self.pill.setMovableByWindowBackground_(True)
        behavior=A.NSWindowCollectionBehaviorCanJoinAllSpaces|A.NSWindowCollectionBehaviorFullScreenAuxiliary
        self.pill.setCollectionBehavior_(behavior)
        view=A.NSView.alloc().initWithFrame_(A.NSMakeRect(0,0,310,44)); view.setWantsLayer_(True)
        view.layer().setBackgroundColor_(color(.09,.10,.11).CGColor()); view.layer().setCornerRadius_(22)
        self.pill.setContentView_(view)
        self.status=A.NSTextField.labelWithString_('●  Checker off'); self.status.setFrame_(A.NSMakeRect(13,12,133,19)); self.status.setTextColor_(color(.8,.81,.84)); self.status.setFont_(A.NSFont.boldSystemFontOfSize_(12)); view.addSubview_(self.status)
        for x,w,title,action in [(146,66,'ON/OFF','toggle:'),(212,53,'SCAN','scanOnce:'),(265,34,'···','settings:')]:
            button=A.NSButton.buttonWithTitle_target_action_(title,self,action); button.setFrame_(A.NSMakeRect(x,7,w,30)); button.setBezelStyle_(A.NSBezelStyleRounded); view.addSubview_(button)
        self.pill.orderFrontRegardless()
        self.overlay=A.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(screen.frame(),A.NSWindowStyleMaskBorderless,A.NSBackingStoreBuffered,False)
        self.overlay.setOpaque_(False); self.overlay.setBackgroundColor_(A.NSColor.clearColor()); self.overlay.setHasShadow_(False); self.overlay.setIgnoresMouseEvents_(True); self.overlay.setLevel_(A.NSFloatingWindowLevel-1); self.overlay.setCollectionBehavior_(behavior)
        self.overlay_view=OverlayView.alloc().initWithFrame_(A.NSMakeRect(0,0,screen.frame().size.width,screen.frame().size.height)); self.overlay_view.setAutoresizingMask_(A.NSViewWidthSizable|A.NSViewHeightSizable); self.overlay.setContentView_(self.overlay_view)
        self.overlay.orderOut_(None)
        threading.Thread(target=self.work,daemon=True).start()
        self.timer=NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(.12,self,'poll:',None,True)

    @objc.python_method
    def work(self):
        engine=None
        while True:
            job=self.jobs.get()
            if job is None: return
            ident,screen,ignored,excluded=job
            try:
                if engine is None:
                    from mac_engine import Engine
                    engine=Engine()
                result=engine.scan(screen,ignored,excluded)
                self.events.put((ident,result,None))
            except Exception as e: self.events.put((ident,[],str(e)))

    @objc.python_method
    def pause(self):
        self.live=False; self.generation+=1; self.overlay.orderOut_(None); self.count=0
        self.status.setStringValue_('●  Checker off'); self.status.setTextColor_(color(.8,.81,.84))

    @objc.python_method
    def request(self):
        if self.busy: return
        if not Q.CGPreflightScreenCaptureAccess():
            self.pause(); Q.CGRequestScreenCaptureAccess()
            alert=A.NSAlert.alloc().init(); alert.setMessageText_('Screen Recording permission required'); alert.setInformativeText_('Allow Terminal or Python under System Settings → Privacy & Security → Screen & System Audio Recording. Then restart Spell Checker.'); alert.runModal(); return
        screen=A.NSScreen.mainScreen(); frame=screen.frame(); number=screen.deviceDescription()['NSScreenNumber']
        self.overlay.orderOut_(None); self.overlay.setFrame_display_(frame,False)
        self.generation+=1; self.busy=True
        self.status.setStringValue_('●  Scanning…'); self.status.setTextColor_(color(.4,.88,.62))
        self.jobs.put((self.generation,(int(number),frame.size.width,frame.size.height,screen.backingScaleFactor()),tuple(self.ignored),(self.pill.windowNumber(),self.overlay.windowNumber())))

    def toggle_(self,sender):
        if self.live or self.busy or self.overlay.isVisible(): self.pause()
        else: self.live=True; self.next_at=0; self.request()

    def scanOnce_(self,sender): self.request()

    def poll_(self,timer):
        try:
            while True:
                ident,issues,error=self.events.get_nowait(); self.busy=False
                if ident!=self.generation: continue
                if error:
                    self.pause(); self.status.setStringValue_('●  Scan failed')
                    alert=A.NSAlert.alloc().init(); alert.setMessageText_('Scan failed'); alert.setInformativeText_(error); alert.runModal(); continue
                self.count=len(issues); self.overlay_view.issues=issues; self.overlay_view.setNeedsDisplay_(True)
                if issues: self.overlay.orderFrontRegardless()
                else: self.overlay.orderOut_(None)
                self.pill.orderFrontRegardless(); self.status.setStringValue_(f'●  {self.count} issues' if self.count else '●  No issues')
                self.next_at=time.monotonic()+self.interval
        except queue.Empty: pass
        if self.live and not self.busy and time.monotonic()>=self.next_at: self.request()

    def settings_(self,sender):
        self.pause(); alert=A.NSAlert.alloc().init(); alert.setMessageText_('Spell Checker settings'); alert.setInformativeText_('Ignored brand names and words (comma separated). Live scans run every 3 seconds by default.');
        entry=A.NSTextField.alloc().initWithFrame_(A.NSMakeRect(0,0,300,26)); entry.setStringValue_(', '.join(self.ignored)); alert.setAccessoryView_(entry)
        for label in ['Save','Cancel','Quit']: alert.addButtonWithTitle_(label)
        response=alert.runModal()
        if response==A.NSAlertFirstButtonReturn:
            self.ignored=[x.strip() for x in entry.stringValue().split(',') if x.strip()]
            CONFIG.parent.mkdir(parents=True,exist_ok=True); CONFIG.write_text(json.dumps({'ignored':self.ignored,'interval':self.interval}))
        elif response==A.NSAlertThirdButtonReturn: A.NSApp.terminate_(None)

if __name__=='__main__':
    if sys.platform!='darwin': raise SystemExit('Requires macOS 14 or later.')
    app=A.NSApplication.sharedApplication(); app.setActivationPolicy_(A.NSApplicationActivationPolicyAccessory)
    delegate=Controller.alloc().init(); app.setDelegate_(delegate); AppHelper.runEventLoop()
