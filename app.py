import i18n
from i18n import tr
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'.deps'))
import tkinter as tk
from tkinter import ttk as t, filedialog as fd, messagebox as msg
from core import *
import matplotlib as mpl
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
mpl.rcParams.update({'font.family':['Microsoft YaHei','DejaVu Sans'],'font.size':9,'axes.unicode_minus':False,
                     'axes.spines.top':False,'axes.spines.right':False,'axes.edgecolor':'#9aabb7'})
TEAL='#00766c'
RED='#c04128'

def bar(parent):
    f=t.Frame(parent)
    f.pack(fill='x',pady=3)
    return f

def label(f,text):
    t.Label(f,text=tr(text)).pack(side='left',padx=4)

def button(f,text,fn):
    t.Button(f,text=tr(text),command=fn).pack(side='left',padx=2)

def combo(f,values,width=8,edit=False,fn=None):
    c=t.Combobox(f,values=[tr(x) for x in values],width=width,state='normal' if edit else 'readonly')
    c.code=lambda:values[c.current()] if c.current()>=0 else c.get()
    c.current(0)
    c.pack(side='left',padx=2)
    if fn: c.bind('<<ComboboxSelected>>',lambda e:fn())
    return c

def table(f,heads,widths):
    box=t.Frame(f)
    box.pack(fill='both',expand=True)
    tr=t.Treeview(box,columns=heads,show='headings',selectmode='browse',height=4)
    for k,w in zip(heads,widths):
        tr.heading(k,text=i18n.tr(k))
        tr.column(k,width=w,minwidth=30,anchor='center')
    sb=t.Scrollbar(box,command=tr.yview)
    tr.configure(yscrollcommand=sb.set)
    sb.pack(side='right',fill='y')
    tr.pack(fill='both',expand=True)
    tr.tag_configure('alert',foreground=RED,background='#fff2e9')
    tr.tag_configure('muted',foreground='#738494')
    return tr

from library import Library, suggest
import shape

class App(Library):
    def __init__(self,root,path=None):
        self.root=root
        root.title('Alysa’s HPLC Analyzer   /   V2.2   ·   Clarity UV')
        root.geometry('1370x830')
        root.state('zoomed')
        root.protocol('WM_DELETE_WINDOW',self.quit)
        root.report_callback_exception=lambda k,e,tb:msg.showerror(tr('操作未完成'),str(e) or k.__name__)
        st=t.Style()
        st.theme_use('clam')
        st.configure('.',font=('Microsoft YaHei UI',9),background='#eff4f7',foreground='#153247')
        st.configure('Treeview',background='white',rowheight=25)
        st.map('Treeview',background=[('selected',TEAL)],foreground=[('selected','white')])
        st.configure('TButton',padding=(6,4),width=0)
        st.configure('TNotebook.Tab',padding=(14,6))
        self.path=path
        self.b=Batch.open(path) if path else Batch()
        self.dirty=False
        self.current=None
        self.build()

    def build(self):
        root=self.root
        top=bar(root)
        t.Button(top,text='English' if i18n.language=='zh' else '中文',command=self.switch_language).pack(side='right',padx=8)
        tk.Label(top,text='  Alysa’s   /   HPLC  ',font=('Segoe UI',14,'bold'),fg=TEAL,bg='#eff4f7').pack(side='left')
        for title,fn in [(tr('档案库'),self.library),(tr('新实验导入'),self.fresh),(tr('归档 / 记录卡'),self.archive),(tr('新批次'),lambda:self.load(True)),(tr('打开'),self.load),(tr('保存'),self.save),(tr('另存'),lambda:self.save(True)),
                ('追加文件 / ZIP / RAR',self.imports),(tr('追加目录'),lambda:self.imports(True)),(tr('计划 CSV'),self.plan),
                (tr('配置与备注'),self.config),(tr('核查'),self.inspect),(tr('导出 CSV'),self.csv),(tr('图 → PNG'),self.png)]:
            if title=='追加文件 / ZIP / RAR': top=bar(root)
            button(top,title,fn)
        self.info=tk.Label(root,bg='#153247',fg='white',anchor='w',padx=12,pady=6,font=('Microsoft YaHei UI',10))
        self.info.pack(fill='x')
        split=t.Panedwindow(root,orient='horizontal')
        split.pack(fill='both',expand=True,padx=6,pady=5)
        left=t.Frame(split,width=470)
        right=t.Frame(split)
        split.add(left,weight=0)
        split.add(right,weight=1)
        f=bar(left)
        self.filters=[]
        for title in [tr('组'),'µg/mL','µL']:
            label(f,title)
            self.filters.append(combo(f,[tr('全部')],6,fn=self.refresh))
        button(f,tr('重置'),self.reset)
        self.tree=table(left,['#',tr('进样'),tr('状态'),'RT',tr('面积')],[39,124,134,59,76])
        self.tree.bind('<<TreeviewSelect>>',self.select)
        self.count=t.Label(left)
        self.count.pack(anchor='w')
        self.parameter_table(right)
        self.tabs=t.Notebook(right)
        self.tabs.pack(fill='both',expand=True)
        self.graphs=[]
        for title in [tr('峰复核'),tr('校准与残差'),'峰形分析']:
            page=t.Frame(self.tabs)
            self.tabs.add(page,text=tr(title))
            f=bar(page)
            if not self.graphs:
                label(f,tr('叠加'))
                self.blank=tk.BooleanVar(value=True)
                t.Checkbutton(f,text=tr('同方法同体积空白'),variable=self.blank,command=self.draw).pack(side='left')
                self.mode=combo(f,['无样品','比较方法','比较样品','筛选内全部'],12,fn=self.draw)
                self.zoom=tk.BooleanVar()
                t.Checkbutton(f,text=tr('目标窗口'),variable=self.zoom,command=self.draw).pack(side='left')
            elif title=='峰形分析':
                self.view=combo(f,['单峰测量','按浓度','按体积','新旧方法'],10,fn=self.draw)
                self.metric=combo(f,['T5','W05','N','As','W5','W50','Rs'],6,fn=self.draw)
                self.lines={}
                for name in ['基线','峰高','5%','10%','50%']:
                    v=self.lines[name]=tk.BooleanVar(value=True)
                    t.Checkbutton(f,text=tr(name),variable=v,command=self.draw).pack(side='left')
                button(f,tr('计算说明'),self.formulas)
            else:
                label(f,tr('当前针所在组和体积 · 使用左侧筛选范围 · 单针仅作探索比较'))
            fig=Figure(figsize=(5,2.7),dpi=96,layout='constrained')
            can=FigureCanvasTkAgg(fig,page)
            nav=NavigationToolbar2Tk(can,page,pack_toolbar=False)
            nav.pack(side='bottom',fill='x')
            can.get_tk_widget().pack(fill='both',expand=True)
            self.graphs.append((fig,can,nav))
        self.tabs.bind('<<NotebookTabChanged>>',lambda e:self.draw())
        row=bar(right)
        button(row,tr('计算详情'),self.calculation_details)
        self.details=t.Label(row,anchor='w')
        self.details.pack(side='left',fill='x',expand=True,padx=5)
        f=bar(right)
        self.fields=[]
        for title,opts in [(tr('组'),GROUPS),('µg/mL',['','4','8','16']),('µL',['6','12']),('空白',['','Blank','Blank2','BlankMP'])]:
            label(f,title)
            self.fields.append(combo(f,opts,8,True))
        button(f,tr('恢复命名规则'),lambda:self.record(True))
        f=bar(right)
        label(f,'Clarity')
        self.peakbox=combo(f,['—'],53)
        self.action=combo(f,['自动判定','人工确认','人工排除','运行异常','未检出目标峰'],14)
        f=bar(right)
        label(f,tr('原因 / 备注'))
        self.reason=t.Entry(f,width=38)
        self.reason.pack(side='left',fill='x',expand=True)
        button(f,tr('记录修改'),self.record)
        button(f,tr('原文件与历史'),lambda:self.inspect(True))
        t.Label(root,text=tr('  RAR 读取使用 Windows tar.exe，若不支持请用 7-Zip 解压后导入目录。   ·   RT / W05 为 min，面积 mAU·s，峰高 mAU。   ·   复核后请保存批次。')).pack(anchor='w')
        self.refresh()

    def switch_language(self):
        # Rebuild widgets only. Keep the batch, review draft, filters and active plot.
        tab=self.tabs.index('current')
        filters=[c.get() if c.current()>0 else None for c in self.filters]
        modes=[c.current() for c in (self.mode,self.view,self.metric)]
        draft=([c.get() for c in self.fields],self.peakbox.current(),self.action.current(),self.reason.get())
        checks=[c.get() for c in (self.blank,self.zoom,*self.lines.values())]
        current=self.current
        self.root.update_idletasks()
        i18n.choose('en' if i18n.language=='zh' else 'zh')
        for widget in self.root.winfo_children():
            widget.destroy()
        self.build()
        self.current=current
        for c,v in zip(self.filters,filters):
            if v is not None: c.set(v)
        for c,i in zip((self.mode,self.view,self.metric),modes): c.current(i)
        for c,v in zip((self.blank,self.zoom,*self.lines.values()),checks): c.set(v)
        self.refresh()
        self.tabs.select(tab)
        self.root.update_idletasks()
        def restore_draft():
            if current and self.current and current['key']==self.current['key']:
                for c,v in zip(self.fields,draft[0]): c.set(v)
                if draft[1]>=0: self.peakbox.current(draft[1])
                self.action.current(draft[2])
                self.reason.delete(0,'end')
                self.reason.insert(0,draft[3])
        self.root.after_idle(restore_draft)
        self.draw()

    def quit(self):
        if self.discard(): self.root.destroy()
    def discard(self):
        if not self.dirty: return True
        ans=msg.askyesnocancel(tr('未保存'),tr('保存当前批次修改？'))
        return ans is False or (ans and self.save())
    def save(self,new=False):
        p=None if new else self.path
        p=p or fd.asksaveasfilename(defaultextension='.alysa',filetypes=[(tr('批次'),'*.alysa')])
        if not p: return False
        if self.b.state.get('card') and self.b.data:
            self.b.state['card']=suggest(self.b)
        self.b.save(p)
        self.path=p
        self.dirty=False
        self.refresh()
        return True
    def load(self,new=False):
        if not self.discard(): return
        p=None if new else fd.askopenfilename(filetypes=[(tr('批次'),'*.alysa')])
        if not new and not p: return
        self.b=Batch.open(p) if p else Batch()
        self.path=p
        self.dirty=False
        self.reset()
    def fresh(self):
        choice=msg.askyesnocancel(tr('新实验'),tr('是：选择文件或压缩包\n否：选择整个目录\n新实验独立建档，不追加到当前批次。'))
        if choice is not None: self.imports(not choice,True)

    def imports(self,folder=False,new=False):
        paths=[fd.askdirectory()] if folder else fd.askopenfilenames()
        if not paths or not paths[0]: return
        if new:
            if not self.discard(): return
            self.b=Batch()
            self.path=None
        self.info.config(text=tr('正在读取并校验文件…'))
        self.root.update_idletasks()
        n=0
        for p in paths:
            try: n+=self.b.add(p)
            except Exception as e: self.b.state['errors'].append(str(p)+' '+str(e))
        self.dirty=True
        self.reset()
        msg.showinfo(tr('导入'),f'{tr('新增 ')}{n} 个文件，完全重复的内容已跳过。\n累计解析错误 {len(self.b.state["errors"])}{tr('，详情见「核查」。')}')
        if n:
            if new and not any(r['actual'] in ('N','O') for r in self.b.rows()):
                self.b.cfg['compound']=tr('待确认')
            self.archive()
    def plan(self):
        p=fd.askopenfilename(filetypes=[(tr('计划 CSV'),'*.csv')],title=tr('首列 name，每行一针。导入将替换旧计划'))
        if p:
            with open(p,encoding='utf-8-sig',newline='') as f:
                names=[a[0].strip() for a in csv.reader(f) if a and a[0].strip()]
            if not names or names[0].lower()!='name': raise ValueError(tr('首列标题应为 name'))
            self.b.state['plan']=names[1:]
            self.dirty=True
            self.reset()
    def reset(self):
        for c in self.filters: c.set(tr('全部'))
        self.refresh()
    def refresh(self):
        old=self.current and self.current['key']
        self.rows=self.b.rows()
        counts=Counter(r['meta'][0] for r in self.rows if r['ids'])
        self.info.config(text=('● ' if self.dirty else '')+(self.b.state.get('card',{}).get('title',Path(self.path).name)[:32] if self.path else tr('未保存批次'))+
            '    /    '+self.b.cfg['compound']+'     '+str(sum(r['paired'] for r in self.rows))+tr(' 针配对     ')+
            '    '.join(f'{g}  {counts[g]}' for g in GROUPS)+f'{tr('     计划缺失 ')}{sum(not r["ids"] for r in self.rows)}{tr('    解析错误 ')}{len(self.b.state["errors"])}')
        for i,c in enumerate(self.filters):
            vals=sorted({r['meta'][i] for r in self.rows if r['meta'][i]},key=lambda x:float(x) if i else x)
            c.configure(values=[tr('全部')]+vals)
            if c.get() not in vals: c.current(0)
        self.visible=[r for r in self.rows if all(f.get() in (tr('全部'),r['meta'][i]) for i,f in enumerate(self.filters))]
        self.tree.delete(*self.tree.get_children())
        pick='0'
        for j,r in enumerate(self.visible):
            if r['key']==old: pick=str(j)
            warn=r['flag'] or r['actual']!=r['meta'][0][-1] or not r['paired'] or r['status'] in ['配对冲突','运行异常','人工排除']
            self.tree.insert('','end',iid=str(j),values=(r['seq'],r['name'],('! ' if warn else '')+tr(r['status']),*(r['peak'] or ['—','—'])[:2]),tags=('alert' if warn else '' if r['use'] else 'muted',))
        self.count.config(text=f"{tr('显示 ')}{len(self.visible)}{tr(' 行   ·   可拟合 ')}{sum(r['use'] for r in self.visible)}{tr(' 针   ·   ! 见核查')}")
        if self.visible:
            self.tree.selection_set(pick)
            self.tree.see(pick)
        self.select()
    def select(self,event=None):
        sel=self.tree.selection()
        self.current=r=self.visible[int(sel[0])] if sel else None
        self.show_parameters(r)
        self.reason.delete(0,'end')
        self.action.current(0)
        if not r:
            self.details.config(text=tr('导入 Clarity 导出文件，或打开 .alysa 批次'))
            self.peakbox.set('—')
            for c in self.fields: c.set('')
        else:
            for c,val in zip(self.fields,r['meta']): c.set(val)
            opts=[tr('— 未选峰 —')]+[('{} #{}   RT {}   A {}   H {}   W05 {}'.format('★' if i in r['cand'] else ' ',i+1,*p)) for i,p in enumerate(r['peaks'])]
            self.peakbox.configure(values=opts)
            self.peakbox.current(0 if r['index'] is None else r['index']+1)
            if r['history']:
                self.action.set(tr(r['history'][-1]['action']))
                self.reason.insert(0,r['history'][-1]['reason'])
            alert=tr(' ⚠ 方法与组名不一致') if r['actual']!=r['meta'][0][-1] else ''
            self.details.config(text=f"{r['name']}   ·   {tr(r['status'])}   ·   {origin(r)}   ·   {PureWindowsPath(r['method']).name}{alert}")
        self.draw()
    def record(self,restore=False):
        r=self.current
        if not r or not r['ids']: return
        g,c,v,b=[x.get().strip() for x in self.fields]
        if not restore:
            if g not in GROUPS or not (bool(c)^bool(b)) or number(v)<=0 or (c and number(c)<=0):
                raise ValueError(tr('请选择组和正体积，浓度与空白只填一项'))
            v=format(number(v),'g')
            if c: c=format(number(c),'g')
        action=self.action.code()
        index=self.peakbox.current()-1
        if action=='人工确认' and index<0: raise ValueError(tr('请选择峰'))
        meta=None if restore or [g,c,v,b]==r['auto'] else [g,c,v,b]
        self.b.review(r['key'],meta,action,index if action=='人工确认' else None,self.reason.get())
        self.dirty=True
        self.refresh()


    def draw(self):
        idx=self.tabs.index('current')
        fig,can,nav=self.graphs[idx]
        fig.clear()
        nav.update()
        r=self.current
        if not r:
            fig.text(.5,.55,tr('Alysa’s HPLC Analyzer\n\n打开批次或导入色谱数据'),ha='center',color=TEAL,fontsize=15)
        elif idx==2:
            shape.plot(fig,r,self.visible,self.view.code(),self.metric.get(),self.lines)
        elif idx==0:
            ax=fig.subplots()
            win=self.b.cfg['windows'].get(r['actual'])
            mode=self.mode.code()
            overlays=[]
            for s in self.rows:
                if s is r or not s['xy'] or s['status']=='配对冲突': continue
                blank=self.blank.get() and matched(r,s,'空白')
                if blank or (mode=='筛选内全部' and s in self.visible) or (mode.startswith('比较') and matched(r,s,mode[2:])):
                    overlays.append(s)
                    ax.plot(*zip(*s['xy']),lw=.95,alpha=.72,label=s['name']+(' · '+str(s['peak'][1]) if s['peak'] else ''))
            if r['xy']:
                ax.plot(*zip(*r['xy']),color=RED if r['flag'] else TEAL,lw=1.6,label=r['name']+(' · '+str(r['peak'][1]) if r['peak'] else ''))
                for i in r['cand']:
                    x=r['peaks'][i][0]
                    y=min(r['xy'],key=lambda p:abs(p[0]-x))[1]
                    ax.scatter([x],[y],c=RED,s=24,zorder=5)
                    ax.annotate(f'  #{i+1}  {x}',(x,y))
            if win:
                ax.axvspan(*win,color=TEAL,alpha=.08)
                if self.zoom.get(): ax.set_xlim(win[0]-.35,win[1]+.35)
            if r['xy'] or overlays:
                if len(overlays)<9: ax.legend(fontsize=8,frameon=False)
            ax.set(xlabel=tr('时间 / min'),ylabel='UV / mAU',title=f"{r['name']}{tr('   ·   叠加 ')}{len(overlays)}{tr(' 针   |   图例数值为 Clarity 面积')}")
            ax.grid(axis='y',alpha=.2)
        else:
            g,c,v,b=r['meta']
            group=[s for s in self.visible if s['meta'][::2]==[g,v] and s['meta'][1]]
            model=fit(group)
            ax,res=fig.subplots(2,1,sharex=True,height_ratios=[2,1])
            count=sum(s['use'] for s in group)
            ax.set_title(f"{self.b.cfg['compound']}  /  {g} · {v}{tr(' µL    实际样品 ')}{sum(bool(s['ids']) for s in group)}{tr(' 针   可用 ')}{count}{tr('   无面积 ')}{sum(not s['peak'] for s in group)}")
            for use,color,mark,title in [(True,TEAL,'o',tr('纳入候选')),(False,RED,'x',tr('排除'))]:
                pts=[(float(s['meta'][1]),s['peak'][1]) for s in group if s['peak'] and s['use']==use]
                if pts: ax.scatter(*zip(*pts),color=color,marker=mark,label=title)
            if model:
                a,b,r2,errors=model
                x=[float(s['meta'][1]) for s in group if s['use']]
                ends=[min(x),max(x)]
                ax.plot(ends,[a*u+b for u in ends],color='#42628c',lw=1,label=f'y = {a:.5g}x {b:+.5g}   R² = {round(r2,6) if r2 is not None else "—"}')
                res.scatter(x,list(errors.values()),color=TEAL)
            else: ax.text(.5,.5,tr('至少需要两个不同浓度'),transform=ax.transAxes,ha='center')
            if ax.collections: ax.legend(frameon=False,fontsize=8)
            res.axhline(0,color='#9aabb7',lw=1)
            ax.set_ylabel(tr('面积 / mAU·s'))
            res.set(ylabel=tr('残差'),xlabel=tr('浓度 / µg/mL'))
        can.draw_idle()

    def parameter_table(self,parent):
        import tkinter.font as fonts
        box=tk.Frame(parent,bg='white')
        box.pack(fill='x',pady=(0,4))
        headers=[tr('RT 保留时间'),tr('A 峰面积'),tr('H 峰高'),tr('W₀.₅ 半峰宽'),tr('W₀.₀₅ 峰宽'),tr('T₅ 拖尾'),tr('As 不对称'),tr('N 理论板数'),tr('Rs 分离度')]
        units=['min','mAU·s','mAU','min','min','','','','']
        for col,n,text,bg in [(0,4,tr('Clarity  ·  原始结果'),'#195b9b'),(4,5,tr('Alysa  ·  计算结果'),'#006a50')]:
            tk.Label(box,text=text,bg=bg,fg='white',font=('Microsoft YaHei UI',-14,'bold'),pady=3).grid(row=0,column=col,columnspan=n,sticky='ew',padx=1)
        self.cells=[]
        self.number_font=fonts.Font(family='Segoe UI',size=-19,weight='bold')
        heading=fonts.Font(family='Microsoft YaHei UI',size=-13)
        for i,(name,unit) in enumerate(zip(headers,units)):
            box.columnconfigure(i,weight=1,uniform='parameter')
            fg,bg=('#124d86','#eaf4ff') if i<4 else ('#00593f','#e3f7ef')
            for j,(text,font) in enumerate([(name,heading),('—',self.number_font),(unit,('Segoe UI',-12))],1):
                cell=tk.Label(box,text=text,font=font,width=1,fg=fg,bg=bg,padx=0,pady=0)
                cell.grid(row=j,column=i,sticky='ew',padx=1)
                if j==2: self.cells.append(cell)
        def resize(event=None):
            width=box.winfo_width()//9-5
            if width<10: return
            for font,n,strings in [(heading,13,headers),(self.number_font,20,[c['text'] for c in self.cells])]:
                font.configure(size=-n)
                while n>10 and max(map(font.measure,strings))>width:
                    n-=1
                    font.configure(size=-n)
        self.resize_table=resize
        box.bind('<Configure>',resize)

    def show_parameters(self,r):
        values=['—']*9
        if r and r['peak'] and r['status']!='配对冲突':
            d=shape.analyze(r)
            values=[shape.fmt(v) for v in r['peak']]+[shape.fmt(d[k]) for k in ('W5','T5','As','N','Rs')]
        for cell,value in zip(self.cells,values):
            cell.config(text=value)
        self.resize_table()

    def calculation_details(self):
        r=self.current
        if not r: return msg.showinfo(tr('计算详情'),tr('请先选择进样'))
        d=shape.analyze(r)
        lines=[r['name']+'   ·   '+tr(r['status']),f"{tr('文件时间 ')}{r['time']}    Sample Injected {r['injected']}",
               tr('峰表')+(tr('已导入') if r['areaFile'] else tr('缺失'))+tr('    ★ 表示窗口内候选峰'),
               '', tr('Clarity 提供 RT、A、H 和半峰宽。Alysa 不重新积分。'),
               tr('UV 局部基线取 RT ± 2 W₀.₅ 两端各 5% 样点均值连线。'),d['reason']]
        for level in ('10%','50%'):
            ends=d.get('lines',{}).get(level)
            if ends: lines.append(f'{level}{tr(' 交点 ')}{ends[0][0]:.4f} / {ends[1][0]:.4f} min')
        lines.extend([tr('T₅ 取 5% 峰高，As 取 10% 峰高。'),tr('N 和 Rs 由 Clarity 保留时间和半峰宽推算。'),
                      tr('Rs 邻峰 RT ')+shape.fmt(d['neighbor'])+' min' if d['Rs'] is not None else tr('Rs 缺失：无有效峰对、峰宽或信号异常。')])
        msg.showinfo(tr('计算详情'),'\n'.join(lines))

    def formulas(self):
        msg.showinfo(tr('峰形计算与来源'), tr('''Clarity 原表提供 RT、A、H、W05（半峰宽），不重新积分。
N = 5.54 × (RT / W05)²
Rs = 1.18 × |RT₂ − RT₁| / (W05₁ + W05₂)
取同针 RT 最近的其他积分峰。两者均用 Clarity 数据。

UV 图的高度和宽度独立估算。RT ± 2 W05 内两端各 5% 样点均值连线作基线。扣基线后，以峰顶为中心，线性插值左右交点 L、R。
W5、W50 = R − L，分别在 5%、50% 高度测量。
T5 = W5 / [2 × (峰顶时间 − L₅)]
As = (R₁₀ − 峰顶时间) / (峰顶时间 − L₁₀)
交点不唯一、噪声过大或邻峰干扰时留空。

趋势图只显示筛选中可拟合的样品。新旧方法固定当前针样品状态和体积，按浓度对照。W05 为 Clarity，W50 为 UV。'''))

    def inspect(self,one=False):
        w=tk.Toplevel(self.root)
        w.title(tr('原始来源与复核记录') if one else tr('待核查项目与导入问题'))
        box=tk.Text(w,width=105,height=30,wrap='word',font=('Microsoft YaHei UI',10))
        box.pack(expand=True,fill='both')
        lines=[] if one else self.b.state['errors'][:]
        for r in ([self.current] if one and self.current else self.rows):
            if not one and r['paired'] and not r['flag'] and r['actual']==r['meta'][0][-1] and r['status'] not in ['人工排除','运行异常','多峰待确认','命名待核查']: continue
            lines.append(f"\n{r['key']}   {tr(r['status'])}   UV |max| {r['max']}{tr(' mAU   方法 ')}{r['method']}")
            if r['actual']!=r['meta'][0][-1]: lines.append(tr('注意：实际方法与命名不符，按实际方法匹配'))
            lines.append(f"{tr('命名解析 ')}{r['auto']}{tr('    当前 ')}{r['meta']}")
            for h in r['ids']:
                d=self.b.data[h]
                lines.append(self.b.state['files'][h]+'\n'+d['header']+'  ID '+d['sample']+tr('  Inj. Volume 原值 ')+d['volume']+'\nSHA256 '+h)
            for record in r['history']: lines.append(json.dumps(record,ensure_ascii=False))
        box.insert('1.0','\n'.join(lines) or tr('未发现配对或导入问题'))
        box.config(state='disabled')
    def config(self):
        w=tk.Toplevel(self.root)
        w.title(tr('批次配置'))
        t.Label(w,text=tr('N 新方法 / O 旧方法  ·  windows 为分钟  ·  gradient 为 [min, ACN %]  ·  正则依次捕获组、浓度、空白、体积')).pack()
        box=tk.Text(w,width=95,height=22,undo=True,font=('Consolas',11))
        box.pack(expand=True,fill='both')
        box.insert('1.0','{\n'+',\n'.join('  '+json.dumps(k)+': '+json.dumps(v,ensure_ascii=False) for k,v in self.b.cfg.items())+'\n}')
        def apply():
            c=json.loads(box.get('1.0','end'))
            validate(c)
            old=self.b.cfg
            try:
                self.b.state['config']=c
                self.b.rows()
            except Exception:
                self.b.state['config']=old
                raise
            self.dirty=True
            self.reset()
            w.destroy()
        button(bar(w),tr('应用配置'),apply)
        w.grab_set()
    def csv(self):
        p=fd.asksaveasfilename(defaultextension='.csv',title=tr('导出当前筛选全部行'),filetypes=[(tr('结果'),'*.csv')])
        if p:
            if Path(p).suffix.lower()!='.csv': raise ValueError(tr('请使用 .csv 扩展名'))
            export_csv(p,self.visible,self.b)
    def png(self):
        p=fd.asksaveasfilename(defaultextension='.png',filetypes=[(tr('图'),'*.png')])
        if p:
            if Path(p).suffix.lower()!='.png': raise ValueError(tr('请使用 .png 扩展名'))
            self.graphs[self.tabs.index('current')][0].savefig(p,dpi=180)

if __name__=='__main__':
    root=tk.Tk()
    App(root,sys.argv[1] if len(sys.argv)>1 else None)
    root.mainloop()

