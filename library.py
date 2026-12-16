from i18n import tr
from pathlib import Path, PureWindowsPath
import json, re, uuid, zipfile, io, hashlib
import tkinter as tk
import i18n
from tkinter import ttk as t, filedialog as fd, messagebox as msg
from core import Batch

HOME=Path(__file__).resolve().parent/'Library'
LABELS={'title':'实验名称','compound':'化合物','date':'实验日期','analyst':'操作人员','method':'方法','purpose':'实验目的',
        'instrument':'仪器','column':'色谱柱','mobile':'流动相','flow':'流速','temp':'柱温','wave':'波长','status':'状态','notes':'备注'}

def suggest(batch):
    rows=[r for r in batch.rows() if r['ids']]
    if not rows: raise ValueError(tr('请先导入实验数据'))
    def names(values): return ' / '.join(sorted(set(filter(None,values))))
    def header(key):
        return names(d.get(key,'') for d in batch.data.values())
    days=[r['time'][:10] for r in rows]
    day=min(days)+(tr(' 至 ')+max(days) if min(days)!=max(days) else '')
    methods=names(PureWindowsPath(r['method']).name for r in rows)
    auto=dict(date=day,method=methods,analyst=header('analyst'),instrument=header('instrument'))
    card=dict(title=day+tr(' 实验'),status=tr('分析中'))
    old=batch.state.get('card',{})
    card.update(old)
    for k,value in auto.items():
        if not old.get(k) or old.get(k)==old.get('detected',{}).get(k):
            card[k]=value
    card.update(detected=auto,compound=batch.cfg['compound'],notes=batch.cfg['notes'],
                count=len(rows),samples=names(r['sample'] or r['name'] for r in rows))
    return card

def register(batch,card,existing=None):
    if not card['title'].strip() or not card['compound'].strip(): raise ValueError(tr('请填写实验名称和化合物'))
    HOME.mkdir(exist_ok=True,parents=True)
    path=Path(existing) if existing else HOME/(uuid.uuid4().hex+'.alysa')
    old=batch.state
    batch.state={**old,'card':card,'config':{**batch.cfg,'compound':card['compound'],'notes':card['notes']}}
    try: batch.save(path)
    except Exception:
        batch.state=old
        raise
    return path

def catalog():
    for path in HOME.glob('*.alysa'):
        try:
            with zipfile.ZipFile(path) as z:
                s=json.loads(z.read('batch.json'))
                yield path,{**s['card'],'compound':s['config']['compound'],'notes':s['config']['notes']}
        except Exception as e: yield path,dict(title=tr('读取失败 ')+path.name,notes=str(e))

def backup(path):
    if Path(path).suffix.lower()!='.zip': raise ValueError(tr('备份请选择 ZIP'))
    files=list(HOME.glob('*.alysa'))
    if not files: raise ValueError(tr('档案库为空'))
    tmp=Path(path).with_suffix('.zip.tmp')
    with zipfile.ZipFile(tmp,'w') as z:
        for f in files: z.write(f,f.name)
    tmp.replace(path)
    return len(files)

def restore(path):
    HOME.mkdir(exist_ok=True,parents=True)
    known={hashlib.sha256(p.read_bytes()).digest() for p in HOME.glob('*.alysa')}
    n=0
    with zipfile.ZipFile(path) as z:
        items=[i for i in z.infolist() if i.filename.endswith('.alysa')]
        if not items: raise ValueError(tr('没有找到档案'))
        for i in items:
            b=Batch.open(io.BytesIO(z.read(i)))
            if 'card' not in b.state: raise ValueError(tr('仅支持档案库备份'))
        for i in items:
            raw=z.read(i)
            digest=hashlib.sha256(raw).digest()
            if digest in known: continue
            (HOME/(uuid.uuid4().hex+'.alysa')).write_bytes(raw)
            known.add(digest)
            n+=1
    return n

class Library:
    def managed(self):
        return self.path and Path(self.path).resolve().parent==HOME.resolve()
    def archive(self):
        card=suggest(self.b)
        w=tk.Toplevel(self.root)
        w.title(tr('实验记录卡  /  确认后保存到本地档案库'))
        w.columnconfigure(1,weight=1)
        w.columnconfigure(3,weight=1)
        t.Label(w,text=f"{tr('从进样名和 Clarity 表头识别    ·    ')}{card['count']}{tr(' 针    ·    请检查化合物和方法，初始值可能来自模板')}",foreground='#00766c').grid(row=0,columnspan=4,pady=10)
        values={}
        for i,(k,title) in enumerate(LABELS.items()):
            row,col=1+i//2,i%2*2
            t.Label(w,text=i18n.tr(title)).grid(row=row,column=col,sticky='e',padx=6)
            values[k]=v=tk.StringVar(value=tr(card.get(k,'')) if k=='status' else card.get(k,''))
            widget=t.Combobox(w,textvariable=v,values=[tr('分析中'),tr('已完成'),tr('待核查')],width=32) if k=='status' else t.Entry(w,textvariable=v,width=34)
            widget.grid(row=row,column=col+1,padx=6,pady=4,sticky='ew')
        t.Label(w,text=tr('样品 ID（原始）')).grid(row=9,column=0)
        samples=tk.Text(w,height=4,width=68,wrap='word')
        samples.insert('1.0',card['samples'])
        samples.configure(state='disabled')
        samples.grid(row=9,column=1,columnspan=3,pady=6,sticky='ew')
        def commit(copy=False):
            card.update({k:v.get().strip() for k,v in values.items()})
            path=register(self.b,card,self.path if self.managed() and not copy else None)
            self.path=path
            self.dirty=False
            self.refresh()
            w.destroy()
        t.Button(w,text=tr('更新档案') if self.managed() else tr('确认归档'),command=commit).grid(row=10,column=1,pady=12)
        if self.managed(): t.Button(w,text=tr('另建档案'),command=lambda:commit(True)).grid(row=10,column=2)
        t.Button(w,text=tr('暂不归档'),command=w.destroy).grid(row=10,column=3)
        w.grab_set()

    def library(self):
        w=tk.Toplevel(self.root)
        w.title(tr('实验档案库   /   ')+str(HOME))
        top=t.Frame(w)
        top.pack(fill='x',pady=8)
        t.Label(top,text=tr('搜索名称、日期、化合物、样品或备注')).pack(side='left',padx=6)
        query=tk.StringVar()
        t.Entry(top,textvariable=query,width=28).pack(side='left')
        cols=['date','compound','title','analyst','count','status']
        tree=t.Treeview(w,show='headings',columns=cols,height=13,selectmode='browse')
        for k,size in zip(cols,[190,125,225,95,54,90]):
            tree.heading(k,text=i18n.tr(LABELS.get(k,'针数')))
            tree.column(k,width=size)
        tree.pack(fill='both',expand=True,padx=8)
        detail=t.Label(w,wraplength=790)
        detail.pack(fill='x',padx=10,pady=6)
        entries={}
        def refresh(*args):
            tree.delete(*tree.get_children())
            entries.clear()
            for path,card in sorted(catalog(),key=lambda x:x[1].get('date',''),reverse=True):
                if query.get().casefold() not in str(card).casefold(): continue
                entries[path.name]=(path,card)
                tree.insert('','end',iid=path.name,values=[tr(card.get(k,'')) if k=='status' else card.get(k,'') for k in cols])
            detail.config(text=f'{len(entries)}{tr(' 条记录   ·   双击打开。新实验请先点「新实验导入」，避免追加到旧批次。')}')
        def show(event):
            if tree.selection():
                p,c=entries[tree.selection()[0]]
                detail.config(text='  ·  '.join(c.get(k,'') for k in ('purpose','method','notes'))+'\n'+p.name)
        def openit(event=None):
            if not tree.selection(): return
            p=entries[tree.selection()[0]][0]
            if not self.discard(): return
            self.b=Batch.open(p)
            self.path=p
            self.dirty=False
            self.reset()
            w.destroy()
        def copyout():
            p=fd.asksaveasfilename(parent=w,defaultextension='.zip',filetypes=[(tr('档案备份'),'*.zip')])
            if p: msg.showinfo(tr('已备份'),f'{backup(p)}{tr(' 份已保存档案')}',parent=w)
        def bring():
            p=fd.askopenfilename(parent=w,filetypes=[(tr('档案备份'),'*.zip')])
            if p:
                msg.showinfo(tr('合并恢复'),f'{tr('新增 ')}{restore(p)}{tr(' 份档案，原档案保留')}',parent=w)
                refresh()
        def fresh():
            w.destroy()
            self.fresh()
        for title,fn in [(tr('打开'),openit),(tr('新实验导入'),fresh),(tr('备份全库'),copyout),(tr('合并恢复'),bring)]:
            t.Button(top,text=i18n.tr(title),command=fn).pack(side='left',padx=3)
        query.trace_add('write',refresh)
        tree.bind('<Double-1>',openit)
        tree.bind('<<TreeviewSelect>>',show)
        refresh()
        w.grab_set()

