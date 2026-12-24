"""Synthetic report and synthetic silent clip only. No workspace video."""
import sys,os,json,tempfile,time,threading
from pathlib import Path
os.environ['STUDIO_PORT']='18773'
sys.argv.append('--test')
import server,director
import cv2,numpy as np

def fixture(root):
    key='e'*32
    f=root/key
    f.mkdir()
    spans=[]
    out=cv2.VideoWriter(str(f/'video.mp4'),cv2.VideoWriter_fourcc(*'mp4v'),12,(640,360))
    for i,word in enumerate(['RED','GREEN','BLUE']):
        image=np.zeros((360,640,3),np.uint8)
        image[:,:,2-i]=150
        cv2.putText(image,word,(110,205),cv2.FONT_HERSHEY_SIMPLEX,3,(255,255,255),6)
        cv2.imwrite(str(f/f'{i}.jpg'),image)
        spans.append(dict(start=i*2,end=i*2+2,cut=i+1,ocr='错误识别ABC',logic='本机规则',speech='发'))
        for j in range(24):out.write(image)
    out.release()
    d=dict(id=key,created=1,title='合成测试短片',author='',duration=6,focus='',wave=[],music='',sound={},warnings=[],spans=spans,cues=[dict(start=0,end=.7,text='发')])
    (f/'report.json').write_text(json.dumps(d),'utf8')
    return key,d

def run():
    with tempfile.TemporaryDirectory(dir=server.ROOT/'checks') as tmp:
        key,d=fixture(Path(tmp))
        assert not director.clean_cues(d)
        print('开始无声合成片测试',flush=True)
        result=director.interpret(Path(tmp)/key,dict(kind='codex'),lambda s,p:print(p,s,flush=True))
        print(result['overview'],[s['screen'] for s in result['segments']],result['cues'])
        assert not result['cues'] and result['speech']==''
        assert all(t in s['screen'].upper() for t,s in zip(('RED','GREEN','BLUE'),result['segments']))
        assert '错误识别ABC' not in str(result)
        assert result['stages'][0]['start']==0 and result['stages'][-1]['end']==6
        print('PASS visual agent, silent footage, timed structure')
if __name__=='__main__':run()
