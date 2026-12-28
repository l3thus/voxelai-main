"""İki modülde iki hata. Gerçek 9B önerileri, Voxel araçları ve bağımsız testler."""
import argparse
import ast
import json
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
import ajan, dosya, gorev, motor

# İlk iki giriş görünür. Son üç giriş yalnız son doğrulamada kullanılır.
# Her çiftte ilk dönüş birinci modüle, ikincisi onun çağırıcısına ait.
DEV=[
    ("paket","(x + y - 1) % y","(x + y - 1) // y","n + y - x","n * y - x"),
    ("tutar","x * y + 3","x * y - 3","n // 5 + y","n % 5 + y"),
    ("zaman","x // 2 + y","x * 2 + y","(n - 1) * y","(n - 1) // y"),
    ("mesafe","x - y * 2","x + y * 2","n * y + 1","n - y + 1"),
]
HOLDOUT=[
    ("sayac","(x + 4) // y","(x + 4) % y","n + (x - y)","n + (x * y)"),
    ("stok","x + y // 2","x - y // 2","(n + 3) % y","(n + 3) // y"),
    ("oran","x % y + 2","x // y + 2","n * n + x","n * n - x"),
    ("denge","(x - y) * 3","(x + y) * 3","n - (y * 2)","n % (y * 2)"),
]
INPUTS=[(17,5),(26,4),(7,3),(31,6),(12,2)]
EXPECTED={
    "paket": ([4,7,3,6,6],[3,2,2,5,0]),
    "tutar": ([82,101,18,183,21],[7,5,6,9,3]),
    "zaman": ([39,56,17,68,26],[7,13,5,11,12]),
    "mesafe": ([27,34,13,43,16],[23,31,11,38,15]),
    "sayac": ([1,2,2,5,0],[86,106,23,191,24]),
    "stok": ([15,24,6,28,11],[3,6,3,5,7]),
    "oran": ([5,8,4,7,8],[8,38,9,18,52]),
    "denge": ([66,90,30,111,42],[6,2,0,3,2]),
}
FILES=("alt.py","ana.py")

def expressions(text):
    tree=ast.parse(text,mode="eval")
    nodes=list(ast.walk(tree))
    if len(nodes)>32:raise ValueError("Uzun ifade")
    for node in nodes:
        if isinstance(node,ast.Name) and node.id in ("x","y","n"):continue
        if isinstance(node,ast.Constant) and type(node.value)==int and abs(node.value)<=100:continue
        if not isinstance(node,(ast.Expression,ast.BinOp,ast.Add,ast.Sub,ast.Mult,ast.FloorDiv,ast.Mod,ast.Load)):
            raise ValueError("Desteklenmeyen ifade")
    return tree.body

def replacement(before,answer):
    # Yalnız var olan ifadede bir aritmetik işleç değişebilir. Model metni yürütülmez.
    answer=answer.strip().removeprefix("return ").strip()
    left,right=expressions(before),expressions(answer)
    a,b=list(ast.walk(left)),list(ast.walk(right))
    if len(a)!=len(b):raise ValueError("Yapı değişti")
    changes=0
    for p,q in zip(a,b):
        if isinstance(p,ast.BinOp) and isinstance(q,ast.BinOp) and type(p.op)!=type(q.op):
            p.op=type(q.op)()
            changes+=1
    if changes!=1 or ast.dump(left)!=ast.dump(right):raise ValueError("Tek işlem değişmeli")
    return ast.unparse(left)

def sources(one,two):
    return (f"def ara(x, y):\n    return {one}\n",
            f"from alt import ara\ndef sonuc(x, y):\n    n = ara(x, y)\n    return {two}\n")

def checks(case,inputs):
    rows=["from alt import ara","from ana import sonuc"]
    for function,values in zip(("ara","sonuc"),EXPECTED[case[0]]):
        for x,y in inputs:
            rows.append(f"assert {function}({x}, {y}) == {values[INPUTS.index((x,y))]}")
    return "\n".join(rows)+"\n"

def predict(engine,prompt):
    cfg=dict(model="Voxel",messages=[dict(role="user",content=prompt)],
             chat_template_kwargs={"enable_thinking":False},max_tokens=36,temperature=0,seed=42)
    engine.select_adapter(True,cfg)
    out=engine.request("/v1/chat/completions",cfg)
    return out["choices"][0]["message"]["content"].strip()

def solve(root,case,decide,*,diagnose=True):
    root.mkdir()
    active=[case[1],case[3]]
    for name,code in zip(FILES,sources(*active)):(root/name).write_text(code,"utf8")
    visible=checks(case,INPUTS[:2])
    test="test_akis.py"
    (root/test).write_text(visible,"utf8")
    s=ajan.Session(None,root=root,automatic=True)
    repair=gorev.Repair(diagnose=diagnose)
    s.read_tool(test)
    actions=[]
    result=dict(task=case[0],actions=actions,passed=False)
    for step in range(3):
        args=dict(path=test)
        output=s.use("run_python",args,repair)
        pause=repair.result(s,"run_python",args,output)
        if gorev.passed(output) and not pause:
            hidden="test_son.py"
            (root/hidden).write_text(checks(case,INPUTS[2:]),"utf8")
            s.read_tool(hidden)
            result["passed"]=gorev.passed(s.use("run_python",dict(path=hidden)))
            return result
        if step==2 or pause:return result
        name=repair.target.partition(":")[0]
        if name not in FILES:return result
        idx=FILES.index(name)
        files="".join(p+"\n"+s.read_tool(p)+"\n" for p in FILES)
        prompt=("Two modules contain one wrong arithmetic operator each. Fix only the current failed "
                "function. Preserve operands. Reply with just its corrected return expression. No markdown.\n"
                +files+visible+"\nFailed: "+repair.target+"\n"+repair.hint.split("Başarısız test satırı • ")[-1]
                +"\nReplace in "+name+": return "+active[idx])
        answer=decide(prompt)
        action=dict(file=name,answer=answer[:128])
        actions.append(action)
        try:expr=replacement(active[idx],answer)
        except (ValueError,SyntaxError,RecursionError):
            action["invalid"]=True
            break
        patch=dict(path=name,old="return "+active[idx],new="return "+expr)
        repair.check("edit_file",patch)
        s.use("edit_file",patch,repair)
        repair.edit("edit_file",name)
        active[idx]=expr
    return result

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("split",choices=["dev","holdout","all"])
    parser.add_argument("--baseline",action="store_true")
    args=parser.parse_args()
    cases={"dev":DEV,"holdout":HOLDOUT,"all":DEV+HOLDOUT}[args.split]
    engine=motor.ModeEngine()
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        motor.DATA=dosya.DATA=root
        motor.child_guard()
        try:
            motor.Engine.start(engine)
            if not engine.ready:raise RuntimeError(engine.status)
            print(json.dumps(dict(model=motor.QWEN.name,adapter=engine.label(True),ctx=engine.ctx)),flush=True)
            for case in cases:
                start=time.monotonic()
                result=solve(root/case[0],case,lambda prompt:predict(engine,prompt),diagnose=not args.baseline)
                print(json.dumps(dict(result,seconds=round(time.monotonic()-start,1))),flush=True)
        finally:engine.close()

if __name__=="__main__":main()
