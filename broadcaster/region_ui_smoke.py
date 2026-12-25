"""Exercise the actual Tk confirmation and Stop controls, including high DPI.
Only a synthetic solid-color preview is used; no desktop recording.
"""
import time
import threading
from types import SimpleNamespace
import tkinter as tk
from tkinter import ttk
from PIL import Image
from region_source import dpi_awareness,native_size,normalize_region
from region_ui import RegionUI
from region_audio import MODE_LABEL


def until(root,predicate,seconds=3):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        root.update()
        if predicate():return
        time.sleep(.02)
    raise AssertionError("UI did not reach expected state")


def inside(widget,container):
    assert widget.winfo_ismapped(), f"{widget} not mapped"
    x=widget.winfo_rootx(); y=widget.winfo_rooty()
    cx=container.winfo_rootx(); cy=container.winfo_rooty()
    w=widget.winfo_width(); h=widget.winfo_height()
    assert x>=cx and y>=cy and x+w<=cx+container.winfo_width() and y+h<=cy+container.winfo_height(), (
        str(widget),(x,y,w,h),(cx,cy,container.winfo_width(),container.winfo_height()))
    assert w>=widget.winfo_reqwidth()-1 and h>=widget.winfo_reqheight()-1, (
        str(widget),(w,h),(widget.winfo_reqwidth(),widget.winfo_reqheight()))


def run():
    dpi_awareness()
    root=tk.Tk();root.withdraw()
    browser=tk.Toplevel(root);browser.withdraw()
    sw,sh=native_size()
    assert sw>=640 and sh>=480,(sw,sh)
    ttk.Style(root).theme_use("clam")
    try:
        for requested in (1.3333,2.0,2.5,3.0,4.0):
            root.tk.call("tk","scaling",requested)
            calls=[]
            ui=None
            def start(region):calls.append(("start",region))
            def stop():calls.append(("stop",None));ui.finish()
            def restore():calls.append(("restore",None))
            def resync():calls.append(("resync",None));return True
            ui=RegionUI(root,browser,start,stop,restore,resync)
            until(root,lambda:ui.overlay is not None)
            ui.destroy_windows()
            # Alternate above / below placement and test the minimum margin.
            top=4 if requested==2.5 else 52
            bottom=52 if requested!=2.5 else 60
            ui.region=normalize_region((20,top,sw-40,sh-top-bottom,sw,sh))
            ui.show_confirmation(Image.new("RGB",(1280,720),"#556677"))
            until(root,lambda:ui.go_button.winfo_ismapped())
            dlg=ui.confirm_dialog
            inside(ui.go_button,dlg);inside(ui.cancel_button,dlg)
            inside(ui.system_check,dlg);inside(ui.mic_check,dlg)
            assert ui.system_audio.get() and not ui.mic_audio.get()
            assert dlg.winfo_rootx()>=0 and dlg.winfo_rooty()>=0
            assert dlg.winfo_rootx()+dlg.winfo_width()<=sw and dlg.winfo_rooty()+dlg.winfo_height()<=sh
            before=(dlg.winfo_width(),dlg.winfo_height())
            assert not calls
            if requested==1.3333:
                # Cancel must restore without touching the source.
                ui.cancel_button.invoke();root.update()
                assert calls==[("restore",None)],calls
            else:
                mode={2.0:"system",2.5:"mic",3.0:"both",4.0:"silent"}[requested]
                if mode in ("mic","silent"):ui.system_check.invoke()
                if mode in ("mic","both"):ui.mic_check.invoke()
                ui.go_button.invoke()
                until(root,lambda:any(c[0]=="start" for c in calls))
                assert calls[0]==("start",ui.region if mode=="silent" else (*ui.region,mode)),calls
                inside(ui.stop_control,ui.control_window);inside(ui.resync_control,ui.control_window)
                inside(ui.live_label,ui.control_window)
                b=ui.control_window
                assert b.winfo_height()<=56
                for control in (ui.resync_control,ui.stop_control):
                    assert control.winfo_rooty()>=b.winfo_rooty()+3
                    assert control.winfo_rooty()+control.winfo_height()<=b.winfo_rooty()+b.winfo_height()-3
                    assert str(control.cget("relief"))=="raised" and int(control.cget("borderwidth"))>=2
                # Check the text and fixed button positions after each status.
                button_positions=tuple((c.winfo_rootx(),c.winfo_width()) for c in (ui.resync_control,ui.stop_control))
                for state in ("ON AIR • "+MODE_LABEL[mode],"Resync requested","Resync unavailable","Stopping…"):
                    ui.status.set(state);root.update()
                    inside(ui.live_label,b)
                    assert tuple((c.winfo_rootx(),c.winfo_width()) for c in (ui.resync_control,ui.stop_control))==button_positions
                assert str(ui.resync_control["state"])=="disabled"
                ui.resync_control.invoke();assert len(calls)==1
                run=SimpleNamespace(finished=threading.Event(),bytes=10)
                ui.update(run);root.update()
                assert str(ui.resync_control["state"])=="normal"
                ui.resync_control.invoke();root.update()
                assert calls[-1]==("resync",None)
                assert ui.status.get()=="Resync requested"
                assert len(calls)==2
                run.finished.set();ui.update(run)
                assert str(ui.resync_control["state"])=="disabled"
                ui.resync_control.invoke();assert len(calls)==2
                x,y,w,h,*_=ui.region
                b=ui.control_window
                assert b.winfo_rooty()+b.winfo_height()<=y or b.winfo_rooty()>=y+h,"Stop bar overlapped selected region"
                ui.stop_control.invoke();root.update()
                assert [c[0] for c in calls]==["start","resync","stop","restore"],calls
            print(f"REGION_UI_PASS scaling={requested} actual={root.tk.call('tk','scaling')} dialog={before} compact raised live controls, system audio default, consent controls, Resync All and Stop visible and functional",flush=True)
    finally:root.destroy()

if __name__=="__main__":run()
