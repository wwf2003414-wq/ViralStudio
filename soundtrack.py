from pathlib import Path
from functools import lru_cache
import numpy as np
import re

@lru_cache
def sound_model():
    import onnxruntime as ort
    options=ort.SessionOptions()
    options.intra_op_num_threads=3
    return ort.InferenceSession(str(Path(__file__).with_name('yamnet.onnx')),sess_options=options,providers=['CPUExecutionProvider'])

def db(v):
    return round(20*np.log10(max(float(v),.00001)),1)
def classify(x):
    model=sound_model()
    segments=[]
    # YAMNet predicts at 480 ms intervals from 960 ms windows.
    for i in range(0,len(x),7680*48):
        block=x[i:i+7680*49+320]
        if len(block)<15600:block=np.pad(block,(0,15600-len(block)))
        scores=model.run(['output_0'],{'waveform':block})[0]
        for j,row in enumerate(scores[:48]):
            start=i+7680*j
            if start>=len(x):break
            y=x[start:start+7680]
            speech=float(row[0])
            music=float(max(row[132],row[24]))
            rms=db(np.sqrt(np.mean(y*y)))
            category=('静音 / 低电平' if rms<-52 else
                      '人声与音乐' if music>.18 and speech>.18 else
                      '音乐' if music>.28 else '人声' if speech>.2 else '其他声音')
            segments.append(dict(start=round(start/16000,2),end=round((start+len(y))/16000,2),
                label=category,db=rms,peak=db(np.max(np.abs(y))),music=round(music,3),voice=round(speech,3)))
    return dict(rms=db(np.sqrt(np.mean(x*x))),peak=db(np.max(np.abs(x))),frames=segments)

def annotate(spans,sound,cues):
    frames=sound.get('frames',[])
    for i,s in enumerate(spans):
        a,b=s['start'],s['end']
        group=[f for f in frames[int(a/.48):int(b/.48)+1] if f['start']<b and f['end']>a]
        if group:
            mean=db(np.sqrt(np.mean([10**(v['db']/10) for v in group])))
            music=sum('音乐' in f['label'] for f in group)
            s['audio']=dict(db=mean,peak=max(f['peak'] for f in group),music=round(100*music/len(group)))
        # Narrative interpretation is provided exclusively by the visual agent.
