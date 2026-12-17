"""Open an actual ord regtest server in headless Chrome and check both sides of every card."""
import json,subprocess,sys
from wire import HERE
from inscribe import self_test
def browser(port,rows):
    cases=[dict(id=x['id'],question=x['question'],answer=x['answer']) for x in rows]
    subprocess.run(['node',str(HERE/'test_viewer.cjs'),str(port)],input=json.dumps(cases),check=True,text=True,timeout=85)
if __name__=='__main__':
    exe=sys.argv[1] if len(sys.argv)>1 else str(HERE.parent/'Helix-Inscriber/five/viewer/ord-0.29.2/ord')
    result=self_test(exe,browser)
    result['ordinal_viewer_reader']='Chrome checked the actual HTML, prompt, answer and flip back on each ordinal'
    print(json.dumps(result,indent=2))
