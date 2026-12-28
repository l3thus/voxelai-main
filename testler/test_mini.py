"""Gerçek Tk ile kapanışı ayrı süreçte sına. Canlı Voxel'e ve kısayoluna dokunma."""
from pathlib import Path
import subprocess
import sys
import unittest


class MiniShutdownTests(unittest.TestCase):
    def test_shutdown(self):
        for mode in ("quit", "ctrl-c", "never-opened"):
            with self.subTest(mode=mode):
                result=subprocess.run(
                    [sys.executable,"-B","-X","utf8","-W","always",__file__,mode],
                    capture_output=True,encoding="utf8",timeout=12)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                self.assertNotIn("RuntimeWarning",result.stderr)
                self.assertNotIn("Traceback",result.stderr)
                self.assertIn("Kapanış doğrulandı",result.stdout)


def probe(mode):
    import gc, signal, tempfile, threading, tkinter as tk
    from unittest.mock import Mock
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
    import astra

    events=[]
    class Hidden(tk.Tk):
        def __init__(self):
            super().__init__()
            self.withdraw()
            events.append(("created",threading.get_ident()))
            if mode=="ctrl-c":
                self.after(80,lambda:signal.raise_signal(signal.SIGINT))
            else:
                self.after(80,lambda:astra.api(astra.pc,"quit",{}))
        def deiconify(self):pass
        def lift(self):pass
        def destroy(self):
            events.append(("destroyed",threading.get_ident()))
            super().destroy()

    tk.Tk=Hidden
    astra.server=Mock()
    astra.projeler.Projects=Mock()
    astra.child_guard=lambda:None
    astra.engine=Mock(ready=False)
    astra.mini.hotkey=lambda stop:None
    sys.argv=[__file__,"--no-browser"]
    if mode=="never-opened":
        threading.Timer(.1,astra.exit_event.set).start()
    else:
        astra.mini.toggle.set()
    with tempfile.TemporaryDirectory() as tmp:
        astra.DATA=Path(tmp)
        astra.RUNTIME=astra.DATA/"oturum.json"
        astra.main()
        assert not astra.RUNTIME.exists()
        astra.engine.close.assert_called_once()
        astra.server.return_value.server_close.assert_called_once()
    gc.collect()
    ident=threading.main_thread().ident
    expected=[] if mode=="never-opened" else [("created",ident),("destroyed",ident)]
    assert events==expected, events
    print("Kapanış doğrulandı",mode)


if __name__=="__main__":
    probe(sys.argv[1])
