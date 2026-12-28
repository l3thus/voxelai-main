"""Ctrl+Alt+V ile açılıp kapanan, görev çubuğundan bağımsız mini pencere."""
import ctypes
from ctypes import wintypes as w
import threading

class Mini:
    def __init__(self):
        self.toggle=threading.Event()
        self.registered=False

    def hotkey(self,exit_event):
        u=ctypes.windll.user32
        self.registered=bool(u.RegisterHotKey(None,81,0x4003,ord("V")))
        if not self.registered:
            return
        msg=w.MSG()
        try:
            while not exit_event.wait(.12):
                if u.PeekMessageW(ctypes.byref(msg),None,0x312,0x312,1):
                    self.toggle.set()
        finally:
            u.UnregisterHotKey(None,81)
            self.registered=False

    def run(self,pc,exit_event,open_app):
        # Tcl must be created and finalized on the same thread as Python shutdown.
        if threading.current_thread() is not threading.main_thread():
            raise RuntimeError("Mini pencere ana iş parçacığında çalışmalı.")
        threading.Thread(target=self.hotkey,args=(exit_event,),daemon=True).start()
        while not exit_event.is_set() and not self.toggle.wait(.5):
            pass
        if exit_event.is_set():
            return
        import tkinter as tk
        u=ctypes.windll.user32
        u.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
        root=tk.Tk()
        try:
            root.protocol("WM_DELETE_WINDOW",root.withdraw)
            self._window(tk,root,pc,exit_event,open_app)
        finally:
            root.destroy()

    def _window(self,tk,root,pc,exit_event,open_app):
        u=ctypes.windll.user32
        scale=u.GetDpiForWindow(w.HWND(root.winfo_id()))/96 or 1
        px=lambda n:round(n*scale)
        root.tk.call("tk","scaling",scale*96/72)
        root.withdraw()
        root.title("Voxel · Mini")
        root.overrideredirect(True)
        root.attributes("-topmost",True)
        root.geometry(f"{px(420)}x{px(390)}+{max(0,root.winfo_screenwidth()-px(448))}+{max(0,root.winfo_screenheight()-px(460))}")
        root.config(bg="#9959ef")
        main=tk.Frame(root,bg="#120e20",padx=14,pady=10)
        main.pack(fill="both",expand=True,padx=1,pady=1)
        bar=tk.Frame(main,bg="#120e20")
        bar.pack(fill="x")
        label=tk.Label(bar,text="V O X E L",fg="#cba3ff",bg="#120e20",font=("Segoe UI",12,"bold"),cursor="fleur")
        label.pack(side="left")
        offset=[0,0]
        def down(e):
            offset[:]=[e.x_root-root.winfo_x(),e.y_root-root.winfo_y()]
        def drag(e):
            root.geometry("+%d+%d"%(max(0,e.x_root-offset[0]),max(0,e.y_root-offset[1])))
        label.bind("<Button-1>",down)
        label.bind("<B1-Motion>",drag)
        def button(parent,title,fn):
            b=tk.Button(parent,text=title,command=fn,relief="flat",bg="#302047",fg="#eee0ff",activebackground="#7045a0",
                        activeforeground="white",font=("Segoe UI",10),cursor="hand2",padx=9,pady=3)
            b.pack(side="right",padx=3)
            return b
        def show_main():
            root.withdraw()
            open_app()
        button(bar,"×",root.withdraw)
        button(bar,"Tam ekran",show_main)
        def switch():
            if not pc.active:
                pc.mode="assistant" if pc.mode=="coder" else "coder"
        mode=button(bar,"Assistant",switch)
        status=tk.Label(bar,bg="#120e20",fg="#ccaaff",font=("Segoe UI",8))
        status.pack(side="left",padx=9)
        bottom=tk.Frame(main,bg="#120e20")
        bottom.pack(side="bottom",fill="x")
        box=tk.Canvas(main,bg="#120e20",highlightthickness=0,yscrollincrement=1)
        box.pack(fill="both",expand=True,pady=8)
        field=tk.Entry(bottom,relief="flat",insertbackground="white",bg="#251939",fg="white",font=("Segoe UI",11))
        def copy(text):
            root.clipboard_clear()
            root.clipboard_append(text)
            status.config(text="Kopyalandı")
            root.after(1400,lambda:status.config(text="") if not pc.active else None)

        def display(messages):
            top=box.canvasy(0)
            follow=box.yview()[1]>=.99
            width,height=box.winfo_width(),box.winfo_height()
            box.delete("all")
            y=px(4)
            for m in messages:
                start=y
                kind=m["kind"]
                mine=kind=="user"
                message=m["text"]
                if m.get("attached"):
                    message=m["attached"]+"\n"+message
                if kind=="step":
                    item=box.create_text(px(7),y,anchor="nw",text=message,width=width-px(18),
                                         font=("Segoe UI",9),fill="#b4a1d4")
                    y=box.bbox(item)[3]+px(7)
                    continue
                x=width-px(17) if mine else px(15)
                item=box.create_text(x,y+px(10),anchor="ne" if mine else "nw",width=round(width*.79),
                                     text=message,font=("Segoe UI",11),fill="#fffaff")
                left,_,right,end=box.bbox(item)
                left-=px(11)
                right+=px(11)
                end+=px(9)
                r=px(12)
                fill="#7545b1" if mine else "#51213f" if kind=="error" else "#302049"
                bubble=box.create_polygon(left+r,y,right-r,y,right,y,right,y+r,right,end-r,
                    right,end,right-r,end,left+r,end,left,end,left,end-r,left,y+r,left,y,
                    fill=fill,smooth=True,splinesteps=16)
                box.tag_lower(bubble,item)
                for obj in (bubble,item):
                    box.tag_bind(obj,"<Button-3>",lambda e,t=message:copy(t))
                y=end+px(10)
            total=max(y,height)
            box.configure(scrollregion=(0,0,width,total))
            if messages and (follow or messages[-1]["kind"]=="user"):
                top=min(start,total-height)
            box.yview_moveto(max(0,top)/total)

        root.bind("<MouseWheel>",lambda e:box.yview_scroll(-round(e.delta/120*px(46)),"units"))
        root.bind("<Prior>",lambda e:box.yview_scroll(-1,"pages"))
        root.bind("<Next>",lambda e:box.yview_scroll(1,"pages"))
        root.bind("<Control-End>",lambda e:box.yview_moveto(1))
        def submit(event=None):
            if pc.pending:
                show_main()
                return
            if pc.active:
                if event is None:
                    pc.cancel()
                return
            if field.get().strip():
                try:
                    pc.ask(field.get(),pc.mode)
                    field.delete(0,"end")
                except ValueError as e:
                    status.config(text=str(e)[:22])
        go=button(bottom,"Gönder",submit)
        field.pack(fill="x",expand=True,ipady=7)
        field.bind("<Return>",submit)
        root.bind("<Escape>",lambda e:root.withdraw())
        previous=None
        def poll():
            nonlocal previous
            if exit_event.is_set():
                root.quit()
                return
            if self.toggle.is_set():
                self.toggle.clear()
                if root.state()=="withdrawn":
                    root.deiconify()
                    root.lift()
                    field.focus_force()
                else:
                    root.withdraw()
            if root.state()!="withdrawn":
                s=pc.summary()
                mode.config(text=s["mode"].title(),state="disabled" if s["active"] else "normal")
                mark=(s["messages"],box.winfo_width(),box.winfo_height())
                if mark!=previous and box.winfo_width()>50:
                    display(s["messages"])
                    previous=mark
                    status.config(text="")
                if s["active"]:
                    status.config(text="Onay bekliyor" if s["pending"] else "Yazıyor…")
                elif status.cget("text") in ("Yazıyor…","Onay bekliyor"):
                    status.config(text="")
                go.config(text="İncele" if s["pending"] else "Durdur" if s["active"] else "Gönder")
            root.after(180,poll)
        root.after(0,poll)
        try:
            root.mainloop()
        finally:
            # Drop the recursive callback's reference to the widget tree.
            poll=None

