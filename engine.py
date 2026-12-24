"""Local media analysis. All inputs are explicit files in a single job directory."""
import sys, re, subprocess, json, math, base64, os, logging
from pathlib import Path
from functools import lru_cache
ROOT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'packages'))
import numpy as np
import cv2, requests
import jieba
jieba.setLogLevel(logging.WARNING)

def terms(s):
    stop='这个 那个 我们 他们 一个 就是 真的 什么 怎么 如何 可以 为什么 自己 你们 这样 一起 视频 不是 今天 还有 已经 现在 这里 然后 所以 因为 到底 一点 时候 其实 没有 非常 还是 如果 知道 只要 这样 大家 但是 可能 觉得 一下 看到 出来'.split()
    return [t for t in jieba.lcut(s.lower()) if re.fullmatch(r'[\u4e00-\u9fff\w]{2,}',t) and t not in stop and not t.isdecimal()]

def run(args,timeout=900):
    return subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                          check=True, timeout=timeout,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)).stdout

def normalize(p):
    src=p/'input.bin'
    info=json.loads(run(['ffprobe','-v','error','-protocol_whitelist','file','-f',detect(src),'-of','json','-show_streams','-show_format',src]))
    v=next((s for s in info['streams'] if s['codec_type']=='video' and not s.get('disposition',{}).get('attached_pic')),None)
    if not v: raise ValueError('需要带画面的视频文件。')
    d=float(v.get('duration') or info['format'].get('duration',0))
    if not 0.4<=d<=1800: raise ValueError('请使用 0.4 秒至 30 分钟的视频。')
    a=next((s for s in info['streams'] if s['codec_type']=='audio'),None)
    args=['ffmpeg','-v','error','-y','-protocol_whitelist','file','-f',detect(src),'-i',src,'-map',f"0:{v['index']}",'-map','0:a:0?','-t',str(d)]
    if v['codec_name']=='h264' and v.get('pix_fmt')=='yuv420p':
        args+=['-c:v','copy']
    else:
        args+=['-vf','scale=trunc(iw/2)*2:trunc(ih/2)*2','-c:v','libx264','-preset','veryfast','-crf','20','-pix_fmt','yuv420p']
    run(args+['-c:a','copy' if a and a['codec_name']=='aac' else 'aac','-movflags','+faststart',p/'video.mp4'])
    src.unlink()
    return d, bool(a)

def detect(src):
    with src.open('rb') as f: head=f.read(32)
    if head[4:8] in (b'ftyp',b'moov',b'wide',b'mdat',b'free'): return 'mov'
    if head.startswith(b'\x1aE\xdf\xa3'): return 'matroska'
    if head.startswith(b'RIFF') and head[8:12]==b'AVI ':return 'avi'
    raise ValueError('请使用 MP4、MOV、MKV、WebM 或 AVI 视频。')

@lru_cache
def voice():
    import sherpa_onnx
    model=next((ROOT/'speech').glob('*.onnx'))
    return sherpa_onnx.OfflineRecognizer.from_sense_voice(model=str(model),tokens=str(ROOT/'speech/tokens.txt'),num_threads=4,use_itn=True)

def audio(p,report,sound,warnings):
    x=np.frombuffer(run(['ffmpeg','-v','error','-i',p/'video.mp4','-map','0:a:0','-ac','1','-ar','16000','-f','f32le','-']),dtype=np.float32)
    if len(x)<640:return [],[]
    rms=np.sqrt((x[:len(x)//640*640].reshape(-1,640)**2).mean(axis=1))
    ref=float(np.percentile(rms,98))+.0001
    wave=[round(min(1,float(np.max(t))/ref),3) if t.size else 0 for t in np.array_split(rms,min(480,len(rms)))]
    report('测量音量与音乐区间',10)
    try:
        from soundtrack import classify
        sound.update(classify(x))
    except Exception:warnings.append('声音分类暂不可用。')
    model=voice()
    smooth=np.convolve(rms,np.ones(5)/5,'same')
    cues=[]
    i=0
    while i<len(rms):
        end=min(len(rms),i+245)
        if end<len(rms)-12:
            end=i+103+int(np.argmin(smooth[i+103:end]))
        else:end=len(rms)
        seg=x[i*640:end*640]
        if np.max(rms[i:end])>.002:
            stream=model.create_stream()
            stream.accept_waveform(16000,seg)
            model.decode_stream(stream)
            text=re.sub(r'<\|.*?\|>','',stream.result.text).strip()
            if text:
                times=list(stream.result.timestamps)
                start=max(0,min(times[0] if times else 0,(end-i)*.04-.1))
                tokens=list(stream.result.tokens)
                if len(tokens)==len(times) and times:
                    a=0
                    for k in range(1,len(times)+1):
                        if k<len(times) and times[k]-times[k-1]<.48 and not (times[k]-times[a]>3.4 and (tokens[k].startswith(' ') or re.search('[一-龥]',tokens[k]))):
                            continue
                        phrase=re.sub(r'<\|.*?\|>','',''.join(tokens[a:k])).strip()
                        if phrase:
                            t0=round(min(end*.04-.05,i*.04+times[a]),2)
                            t1=round(min(end*.04,i*.04+times[k-1]+.22,i*.04+times[k] if k<len(times) else end*.04),2)
                            cues.append(dict(start=t0,end=t1,text=phrase))
                        a=k
                else:
                    cues.append(dict(start=round(i*.04+start,2),end=round(end*.04,2),text=text))
        i=end
        report('准备语音时间码',int(12+24*i/len(rms)))
    return wave,cues

def cuts(p,d):
    # Compare 6 samples/sec. Distinguish abrupt changes from steady camera motion.
    raw=run(['ffmpeg','-v','error','-i',p/'video.mp4','-vf','fps=6,scale=80:46:flags=area','-pix_fmt','gray','-f','rawvideo','-'])
    frames=np.frombuffer(raw,np.uint8).reshape(-1,46,80)
    dif=[0]+[float(cv2.absdiff(a,b).mean()) for a,b in zip(frames,frames[1:])]
    bounds=[0.]
    for i,val in enumerate(dif):
        if i/6-bounds[-1]<.45 or i/6>d-.4:continue
        neighbors=dif[max(0,i-5):i]+dif[i+1:i+6]
        if val>max(20,2.45*np.median(neighbors)) and val>=max(dif[i-1:i+2]):
            bounds.append(round(i/6,2))
    bounds.append(d)
    spans=[]
    for i,(a,b) in enumerate(zip(bounds,bounds[1:])):
        n=math.ceil((b-a)/6)
        for j in range(n):
            start=round(a+(b-a)*j/n,2)
            end=round(a+(b-a)*(j+1)/n,2)
            vals=dif[round(start*6)+1:round(end*6)]
            spans.append(dict(start=start,end=end,cut=i+1,motion=round(float(np.median(vals)),1) if vals else 0))
    return spans

@lru_cache
def reader():
    from rapidocr_onnxruntime import RapidOCR
    return RapidOCR(intra_op_num_threads=3,inter_op_num_threads=1)

@lru_cache
def detector():
    import onnxruntime as ort
    opts=ort.SessionOptions()
    opts.intra_op_num_threads=3
    session=ort.InferenceSession(str(ROOT/'objects.onnx'),sess_options=opts,providers=['CPUExecutionProvider'])
    grid,strides=[],[]
    for s in (8,16,32):
        y,x=np.mgrid[:416//s,:416//s]
        grid.append(np.stack([x,y],axis=-1).reshape(-1,2))
        strides.extend([s]*x.size)
    return session,np.concatenate(grid),np.array(strides)[:,None]

def objects(frame):
    names='人物 自行车 汽车 摩托车 飞机 公交车 火车 卡车 船 信号灯 消防栓 停车标志 停车计时器 长椅 鸟 猫 狗 马 羊 牛 大象 熊 斑马 长颈鹿 背包 雨伞 手袋 领带 行李箱 飞盘 滑雪板 单板滑雪板 球 风筝 棒球棒 棒球手套 滑板 冲浪板 网球拍 瓶子 酒杯 杯子 叉子 刀 勺子 碗 香蕉 苹果 三明治 橙子 西兰花 胡萝卜 热狗 披萨 甜甜圈 蛋糕 椅子 沙发 盆栽 床 餐桌 马桶 电视 笔记本电脑 鼠标 遥控器 键盘 手机 微波炉 烤箱 烤面包机 水槽 冰箱 书 时钟 花瓶 剪刀 玩具熊 吹风机 牙刷'.split()
    model,grid,strides=detector()
    h,w=frame.shape[:2]
    scale=416/max(w,h)
    ih,iw=int(h*scale),int(w*scale)
    im=np.full((416,416,3),114,np.float32)
    im[:ih,:iw]=cv2.resize(frame,(iw,ih))
    out=model.run(None,{model.get_inputs()[0].name:im.transpose(2,0,1)[None].copy()})[0][0]
    centers=(out[:,:2]+grid)*strides
    sizes=np.exp(out[:,2:4])*strides
    scores=out[:,4]*out[:,5:].max(axis=1)
    classes=out[:,5:].argmax(axis=1)
    boxes=np.hstack([centers-sizes/2,sizes])
    ids=cv2.dnn.NMSBoxes(boxes.tolist(),scores.tolist(),.42,.52)
    ret=[]
    for idx in np.asarray(ids).flatten()[:4]:
        cx,cy=centers[idx]
        if not (0<cx<iw and 0<cy<ih):continue
        pos='左侧' if cx<iw*.34 else '右侧' if cx>iw*.66 else '中间'
        ratio=sizes[idx].prod()/(ih*iw)
        ret.append(pos+names[classes[idx]]+('占画面较大' if ratio>.35 else ''))
    return '、'.join(ret)

def describe(frame,span,model):
    hsv=cv2.cvtColor(frame,cv2.COLOR_BGR2HSV)
    h,s,v=cv2.split(hsv)
    mask=(s>45)&(v>45)
    hue=np.bincount((h[mask]//15).flatten(),minlength=12).argmax()
    color='红 橙 黄 黄绿 绿 青绿 青 蓝 靛蓝 紫 品红 玫红'.split()[hue]+'色为主' if mask.mean()>.12 else '低饱和'
    light='明亮' if v.mean()>168 else '暗调' if v.mean()<94 else '中间调'
    move='变化较快' if span['motion']>=10 else '轻微变化' if span['motion']>=2 else '相对静止'
    span['visual']=f'{light}，{color}，{move}'
    try:
        labels=objects(frame)
        if labels:span['caption']='画面识别 · '+labels
    except Exception:pass
    try:
        result,_=reader()(frame)
        span['ocr']=' · '.join(t[1] for t in result or [] if float(t[2])>.72)[:600]
    except Exception:span['ocr']='识别失败'
    if model:
        r=requests.post('http://127.0.0.1:11434/api/generate',json={'model':model,'stream':False,
           'prompt':'请用中文简洁描述这一帧可见的景别、主体、动作与构图，60字内。不要猜测镜头外的内容。',
           'images':[base64.b64encode(cv2.imencode('.jpg',frame)[1]).decode()]},timeout=90,allow_redirects=False)
        r.raise_for_status()
        span['caption']=r.json()['response'].strip()[:350]

def structure(spans):
    groups=[]
    for i,s in enumerate(spans):
        t=s['speech'] or s['ocr']
        n=len(spans)
        if i==0:
            label,tip=('提问开场','先给观众一个能立刻回答的问题，观察答案在哪一秒出现。') if re.search(r'谁|什么|怎么|为何|为什么|[吗呢?？]|\b(how|why|what|who)\b',t,re.I) else ('开场','对照第一帧和第一句话，找出观众能马上得到的信息。')
        elif i>=n*.65 and re.search('评论|关注|收藏|点赞|下期|记得|试试|转发|私信',t):
            label,tip='行动引导','找到具体动作，检查前文是否给了观众行动的理由。'
        elif re.search('但是|结果却|没想到|其实|反而|不过|竟然|然而',t):
            label,tip='转折','找出转折词前后的信息差，复拍时用对比画面呈现。'
        elif re.search('总结|总之|最后|所以|结论|归根到底',t) or i==n-1:
            label,tip='收束','回看开头的问题，检查结尾交付了什么答案。'
        elif re.search('第一|第二|第三|首先|接着|然后|下一步|步骤',t):
            label,tip='步骤演示','记录每一步的动作与结果，把关键操作保留在画面中。'
        elif re.search('例如|举个|比如|数据|实测|对比|实验|测试',t):
            label,tip='举例验证','标出具体证据，复拍时保持对照条件一致。'
        elif i/n<.25:
            label,tip='铺垫','提取理解后文必需的背景，检查是否可以压缩。'
        elif i/n>.83:
            label,tip='尾段','对照最后几句与开头，检查是否回到主题。'
        else:label,tip='主体展开','对照画面和口播，记录哪里增加了新信息。'
        s['stage']=label
        if not groups or groups[-1]['label']!=label:groups.append(dict(label=label,tip=tip,start=s['start'],evidence=t.strip()[:55]))
        groups[-1]['end']=s['end']
        if not groups[-1]['evidence']:groups[-1]['evidence']=t.strip()[:55]
    return groups

def analyze(p,report,model=''):
    report('检查并准备视频',7)
    d,has_audio=normalize(p)
    warnings=[]
    wave,cues=[],[]
    sound={}
    if has_audio:
        try:wave,cues=audio(p,report,sound,warnings)
        except Exception as e:warnings.append('本地语音识别未完成，请检查语音组件。'+type(e).__name__)
    # Only measurements and candidate time codes go to the visual agent.
    report('定位画面切换',38)
    spans=cuts(p,d)
    cap=cv2.VideoCapture(str(p/'video.mp4'))
    if not cap.isOpened():raise ValueError('无法解码画面。')
    try:
        for i,s in enumerate(spans):
            report('准备分镜索引',42+int(54*i/len(spans)))
            cap.set(cv2.CAP_PROP_POS_MSEC,1000*(s['start']*.5+s['end']*.5))
            ok,frame=cap.read()
            if not ok:
                cap.set(cv2.CAP_PROP_POS_MSEC,1000*s['start'])
                ok,frame=cap.read()
            if not ok:raise ValueError('视频存在无法读取的片段。')
            scale=min(1,960/max(frame.shape[:2]))
            frame=cv2.resize(frame,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA)
            cv2.imwrite(str(p/f'{i}.jpg'),cv2.resize(frame,None,fx=.5,fy=.5))
    finally:cap.release()
    from soundtrack import annotate
    annotate(spans,sound,cues)
    return dict(duration=round(d,2),sound=sound,wave=wave,cues=cues,spans=spans,warnings=warnings,version=3)
