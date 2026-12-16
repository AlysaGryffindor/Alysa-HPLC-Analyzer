from i18n import tr
from shape import analyze
import csv, hashlib, json, math, re, subprocess, zipfile
from pathlib import Path, PureWindowsPath
from datetime import datetime
from collections import Counter

GROUPS = ['NN','NO','ON','OO']
DEFAULT = {
    'compound':'Example compound',
    'pattern':r'^(NN|NO|ON|OO)-(?:X([\d.]+)|(Blank(?:2|MP)?))-(\d+(?:\.\d+)?)$',
    'windows':{'N':[1.0,2.0],'O':[1.0,2.0]},
    'gradient':{'N':[[0,10],[10,60]],'O':[[0,10],[10,60]]},
    'limit_mAU':100,
    'methods':{},
    'notes':''
}

def decode(raw):
    for enc in ['utf-8-sig','cp1252','latin1']:
        try: return raw.decode(enc)
        except UnicodeError: pass

def number(s):
    v=float(s.replace(',','.'))
    if not math.isfinite(v): raise ValueError(tr('非有限值'))
    return v

def parse(raw):
    s=decode(raw)
    def field(name):
        m=re.search(r'(?:^|\t) *'+name+r' *: *\t? *([^\t\r\n]+)',s,re.M)
        return m[1].strip() if m else ''
    d=dict(analyst=field('Analyst'),instrument=field('Instrument'),sample=field('Sample *ID'),method=field('Method'),injected=field('Sample Injected'))
    if s.startswith('Peak No.'):
        key=field('Primary file')
        lines=s.splitlines()
        heads=lines[0].split('\t')
        cols=[heads.index(h) for h in ['Reten. Time [min]','Area [mAU.s]','Height [mAU]','W05 [min]']]
        peaks=[]
        for line in lines[1:]:
            a=line.split('\t')
            if not line.strip() or 'Total' in a or line.startswith('No peak'): break
            if not a[0].strip().isdigit(): raise ValueError(tr('无法解析峰行 ')+line[:45])
            peaks.append([number(a[i]) if a[i].strip() else None for i in cols])
            if None in peaks[-1][:3]: raise ValueError(tr('峰字段不全'))
        d.update(kind='area',peaks=peaks,header=lines[0],volume=field(r'Inj\. Vol\.'))
    else:
        key=PureWindowsPath(field('Data Original')).stem
        h=re.search(r'^\[Min\.\]\s*\[mAU\][ \t]*\r?$',s,re.M)
        if not h: raise ValueError(tr('未识别 Clarity 峰表或 [Min.] [mAU] 曲线'))
        xy=[list(map(number,l.split())) for l in s[h.end():].splitlines() if l.strip()]
        if len(xy)<2 or any(len(p)!=2 for p in xy) or any(b[0]<=a[0] for a,b in zip(xy,xy[1:])):
            raise ValueError(tr('UV 数据列数或时间顺序异常'))
        d.update(kind='uv',xy=xy,header=h[0].strip(),volume=field(r'Inj\. Volume'))
    m=re.fullmatch(r'(.+)_(\d+_\d+_\d{4} \d+_\d+_\d+ [AP]M)_(\d+)',key)
    if not m: raise ValueError(tr('缺少可配对的 Primary file / Data Original 序号和日期'))
    stamp=datetime.strptime(m[2],'%m_%d_%Y %I_%M_%S %p').isoformat(' ')
    d.update(key=key,name=m[1],time=stamp,seq=m[3])
    return d

def sources(p):
    p=Path(p)
    if p.is_dir():
        for f in p.rglob('*'):
            if f.is_file() and f.suffix.lower() in ('.txt','.tsv','.csv'):
                yield str(f),f.read_bytes()
    elif p.suffix.lower()=='.zip':
        with zipfile.ZipFile(p) as z:
            for f in z.infolist():
                if not f.is_dir(): yield str(p)+'!'+f.filename,z.read(f)
    elif p.suffix.lower()=='.rar':
        def tar(*args):
            r=subprocess.run(['tar.exe',*args],capture_output=True,creationflags=0x08000000)
            if r.returncode: raise ValueError(tr('Windows tar.exe 无法读取 RAR，请用 7-Zip 解压后导入目录。')+decode(r.stderr)[:200])
            return r.stdout
        for f in decode(tar('-tf',str(p))).splitlines():
            if f.lower().endswith(('.txt','.csv','.tsv')):
                if any(c in f for c in '*?[]'): raise ValueError(tr('请先解压含通配符的路径'))
                yield str(p)+'!'+f,tar('-xOf',str(p),'--',f)
    else: yield str(p),p.read_bytes()

def interpret(name,cfg):
    m=re.fullmatch(cfg['pattern'],name,re.I)
    if not m: return ['?','','','']
    g,c,b,v=m.groups()
    blank=('BlankMP' if b.upper().endswith('MP') else 'Blank2' if b.endswith('2') else 'Blank') if b else ''
    if g.upper() not in GROUPS or not v or not (bool(c)^bool(b)): return ['?','','','']
    return [g.upper(),format(number(c),'g') if c else '',format(number(v),'g'),blank]

def validate(c):
    if not isinstance(c['methods'],dict) or any(v not in ('N','O') for v in c['methods'].values()):
        raise ValueError(tr('方法映射只能指向 N 或 O'))
    if re.compile(c['pattern']).groups!=4: raise ValueError(tr('命名规则需要四个捕获组'))
    for k in 'NO':
        a,b=c['windows'][k]
        if not 0<=a<b: raise ValueError(tr('窗口需按时间递增'))
        grad=c['gradient'][k]
        if len(grad)<2 or not all(t>=0 and 0<=v<=100 for t,v in grad) or not all(y[0]>x[0] for x,y in zip(grad,grad[1:])):
            raise ValueError(tr('梯度应按时间递增，ACN 为 0–100%'))
    if not (c['limit_mAU']>0 and isinstance(c['notes'],str) and isinstance(c['compound'],str) and c['compound']):
        raise ValueError(tr('请核对阈值、备注与化合物名'))

class Batch:
    def __init__(self):
        self.state=dict(config=json.loads(json.dumps(DEFAULT)),files={},reviews={},plan=[],errors=[])
        self.data={}
        self.raw={}
    @property
    def cfg(self): return self.state['config']
    def add(self,path):
        n=0
        for name,raw in sources(path):
            h=hashlib.sha256(raw).hexdigest()
            if h in self.raw: continue
            try: parsed=parse(raw)
            except Exception as e:
                msg=name+'  |  '+str(e)
                if msg not in self.state['errors']: self.state['errors'].append(msg)
                continue
            # Re-exporting the same UV changes the Converted timestamp.
            if any(d==parsed for d in self.data.values() if d['key']==parsed['key'] and d['kind']==parsed['kind']
                   and parsed['kind']=='uv'): continue
            self.data[h]=parsed
            self.raw[h]=raw
            self.state['files'][h]=name
            n+=1
        return n
    def save(self,path):
        p=Path(path)
        if p.suffix.lower()!='.alysa': raise ValueError(tr('批次扩展名应为 .alysa'))
        tmp=p.with_suffix('.alysa.tmp')
        with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
            z.writestr('batch.json',json.dumps(self.state,ensure_ascii=False,indent=2))
            for h,b in self.raw.items(): z.writestr('raw/'+h,b)
        tmp.replace(p)
    @classmethod
    def open(cls,path):
        b=cls()
        with zipfile.ZipFile(path) as z:
            b.state=json.loads(z.read('batch.json').decode())
            validate(b.cfg)
            for h in b.state['files']:
                raw=z.read('raw/'+h)
                if hashlib.sha256(raw).hexdigest()!=h: raise ValueError(tr('文件校验失败'))
                b.data[h]=parse(raw)
                b.raw[h]=raw
        return b
    def review(self,key,meta,action,index,reason):
        if action in ('人工排除','运行异常') and not reason.strip(): raise ValueError(tr('请填写原因'))
        self.state['reviews'].setdefault(key,[]).append(dict(at=datetime.now().isoformat(timespec='seconds'),meta=meta,action=action,index=index,reason=reason))
    def rows(self):
        pairs={}
        for h,d in self.data.items():
            pairs.setdefault(d['key'],{}).setdefault(d['kind'],[]).append(h)
        rows=[]
        for key,pair in pairs.items():
            ids=sum(pair.values(),[])
            d=self.data[ids[0]]
            u=self.data[pair['uv'][0]] if 'uv' in pair else {}
            a=self.data[pair['area'][0]] if 'area' in pair else {}
            hist=self.state['reviews'].get(key,[])
            rev=hist[-1] if hist else {}
            auto=interpret(d['name'],self.cfg)
            meta=rev.get('meta') or auto
            g,c,v,b=meta
            peaks=a.get('peaks',[])
            actual=self.cfg['methods'].get(PureWindowsPath(a.get('method','')).name,g[-1])
            lo,hi=self.cfg['windows'].get(actual,(0,0))
            cand=[i for i,x in enumerate(peaks) if lo<=x[0]<=hi]
            i=rev.get('index') if rev.get('action')=='人工确认' else cand[0] if len(cand)==1 else None
            peak=peaks[i] if i is not None and i<len(peaks) else None
            xy=u.get('xy',[])
            mx=max((abs(x[1]) for x in xy),default=0)
            flag=mx>self.cfg['limit_mAU']
            conflict=len(ids)>len(pair) or len({self.data[h]['sample'] for h in ids})>1
            if conflict: status='配对冲突'
            elif not u: status='未导入文件（UV）'
            elif rev.get('action') in ('人工排除','运行异常','未检出目标峰'): status=rev['action']
            elif flag and rev.get('action')!='人工确认': status='大信号待核查'
            elif not peaks: status='有曲线但未积分'
            elif g not in GROUPS: status='命名待核查'
            elif not peak: status='多峰待确认' if cand else '未检出目标峰'
            else: status='人工确认' if rev.get('action')=='人工确认' else '窗口单峰'
            rows.append(dict(key=key,name=d['name'],seq=d['seq'],time=d['time'],sample=d['sample'],
                method=a.get('method',''),injected=u.get('injected',''),meta=meta,auto=auto,ids=ids,
                xy=xy,peaks=peaks,cand=cand,peak=peak,index=i,status=status,flag=flag,max=mx,history=hist,
                actual=actual,paired=len(pair)==2 and not conflict,areaFile=bool(a),
                use=bool(c and not b and status in ('窗口单峰','人工确认') and peak and peak[1]>0)))
        count=Counter(r['name'].upper() for r in rows)
        for j,name in enumerate(self.state['plan']):
            if count[name.upper()]:
                count[name.upper()]-=1
                continue
            meta=interpret(name,self.cfg)
            rows.append(dict(key='plan:'+str(j),name=name,seq='',time='~',sample='',method='',injected='',meta=meta,
                auto=meta,actual=meta[0][-1],ids=[],xy=[],peaks=[],cand=[],peak=None,index=None,status='未导入文件',flag=False,max=None,
                history=[],paired=False,areaFile=False,use=False))
        return sorted(rows,key=lambda r:r['time'])

def matched(r,s,mode):
    g,c,v,b=r['meta']
    h,d,w,e=s['meta']
    if g not in GROUPS or h not in GROUPS or v!=w: return False
    same=r['actual']==s['actual']
    if mode=='空白': return bool(e and same)
    if b or e or c!=d: return False
    return (g[0]==h[0] and not same) if mode=='方法' else (same and g[0]!=h[0])

def fit(rows):
    pts=[(float(r['meta'][1]),r['peak'][1],r['key']) for r in rows if r['use']]
    if len(set(x for x,y,k in pts))<2: return None
    x0=sum(x for x,y,k in pts)/len(pts)
    y0=sum(y for x,y,k in pts)/len(pts)
    slope=sum((x-x0)*(y-y0) for x,y,k in pts)/sum((x-x0)**2 for x,y,k in pts)
    intercept=y0-slope*x0
    res={k:y-slope*x-intercept for x,y,k in pts}
    ss=sum((y-y0)**2 for x,y,k in pts)
    return slope,intercept,1-sum(v*v for v in res.values())/ss if ss else None,res


def tail(r):
    d=analyze(r)
    return d['T5'],d['reason']

def export_csv(path,rows,batch):
    models={}
    with open(path,'w',encoding='utf-8-sig',newline='') as out:
        w=csv.writer(out)
        w.writerow(tr('序号,原名,样品ID,文件时间,Sample Injected,Method,实际方法,组,µg/mL,µL,空白,来源,状态,大信号,UV绝对最大mAU,Clarity RT min,Area mAU.s,Height mAU,W05 min,UV T5,UV边界或原因,拟合纳入,斜率,截距,R²,残差,源文件,复核记录,全部Clarity峰 RT Area Height W05,批次备注,UV W5 min,UV As10,UV W50 min,N 半峰宽法,Rs 最近邻,邻峰RT min,实验名称,化合物,操作人员').split(','))
        for r in rows:
            d=analyze(r)
            card=batch.state.get('card',{})
            g,c,v,b=r['meta']
            if (g,v) not in models:
                models[g,v]=fit([s for s in rows if s['meta'][::2]==[g,v]])
            m=models[g,v]
            vals=[*m[:3],m[3].get(r['key'])] if m else [None]*4
            w.writerow([*[r[k] for k in ('seq','name','sample','time','injected','method','actual')],*r['meta'],
                origin(r),tr(r['status']),r['flag'],r['max'],*(r['peak'] or [None]*4),*tail(r),r['use'] and bool(m),
                *vals,' | '.join(batch.state['files'][h] for h in r['ids']),json.dumps(r['history'],ensure_ascii=False),
                json.dumps(r['peaks']),batch.cfg['notes'],*[d[k] for k in ('W5','As','W50','N','Rs','neighbor')],
                card.get('title',''),batch.cfg['compound'],card.get('analyst','')])

def origin(r):
    if r['history'] and r['history'][-1].get('meta'): return tr('手动')
    return tr('原始进样名') if r['ids'] else tr('计划表')

