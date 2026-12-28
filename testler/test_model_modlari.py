"""Mod seçimi, LoRA yalıtımı ve araçsız Coder."""
import sys,unittest,tempfile
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import ajan,motor

class Modes(unittest.TestCase):
    def test_busy_gpu_keeps_vision_on_cpu(self):
        engine=motor.Engine()
        for free in (0,800,1023):
            with patch.object(motor,"free_vram",return_value=free):
                self.assertTrue(engine.profiles()[0][2])
                self.assertTrue(all(layers=="0" for _,layers,_ in engine.profiles()))
        for free in (None,1024,5800):
            with patch.object(motor,"free_vram",return_value=free):
                self.assertEqual(engine.profiles()[0],(24576,"auto",True))

    def test_separate(self):
        engine=motor.ModeEngine()
        engine.ready=True
        engine.proc=Mock()
        engine.proc.poll.return_value=None
        status=[dict(path=str(p),id=j,scale=0.) for j,p in enumerate(reversed(engine.adapters))]
        flags=[]
        def request(path,data=None,timeout=200):
            if path=='/lora-adapters':
                if data is None:return status
                for d in data:status[d['id']]['scale']=d['scale']
                return {}
            tab={z['id']:z['scale'] for z in data['lora']}
            only=[Path(z['path']) for z in status if tab[z['id']]==1.]
            self.assertEqual(only,[engine.adapters[int(data['chat_template_kwargs']['enable_thinking'])]])
            self.assertEqual(tab,{z['id']:z['scale'] for z in status})
            flags.append((only[0],data['max_tokens']))
            return {'choices':[{'message':{'role':'assistant','content':'cevap','reasoning_content':'gizli'}}]}
        engine.request=request
        self.assertTrue(engine.verify_adapters())
        for val in [False,True,True,False]:
            result=engine.chat([],coder=val)
            self.assertNotIn('reasoning_content',result)
        self.assertEqual([z[0] for z in flags],[motor.ASSISTANT_LORA,motor.LORA_500,motor.LORA_500,motor.ASSISTANT_LORA])
    def test_wrong_adapter(self):
        e=motor.ModeEngine()
        e.request=Mock(return_value=[{'id':0,'path':str(motor.LORA),'scale':1}])
        self.assertFalse(e.verify_adapters())
    def test_profile(self):
        self.assertEqual(motor.ModeEngine('colab32').adapter_paths(),[motor.LORA])
        self.assertEqual(motor.ModeEngine('standard').adapter_paths(),[])
    def test_thinking_without_tools(self):
        e=Mock(ready=True,ctx=24576,vision=False)
        e.chat.return_value={'content':'42'}
        with tempfile.TemporaryDirectory() as path:
            s=ajan.Session(e,root=Path(path))
            for mode in ('coder','assistant'):
                s.work('6 çarpı 7 kaç?',mode,'')
                self.assertFalse(e.chat.call_args.args[1])
                self.assertEqual(e.chat.call_args.kwargs['coder'],mode=='coder')

