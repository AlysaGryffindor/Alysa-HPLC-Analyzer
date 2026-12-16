from i18n import tr
"""Peak shape metrics. Widths and retention times use minutes."""
FIELDS = ['W5','T5','As','W50','N','Rs','neighbor','reason']

def analyze(r):
    d=dict.fromkeys(FIELDS)
    def stop(message):
        d['reason']=message
        return d
    xy,p=r['xy'],r['peak']
    if not p: return stop(tr('缺少目标峰'))
    if r['flag'] or not r['paired']: return stop(tr('信号异常或配对不完整'))
    rt,w=p[0],p[3]
    if not w or w<=0: return stop(tr('缺少有效 Clarity 半峰宽'))
    d['N']=5.54*(rt/w)**2
    others=[q for i,q in enumerate(r['peaks']) if i!=r['index']]
    if others:
        q=min(others,key=lambda q:abs(q[0]-rt))
        d['neighbor']=q[0]
        if q[3] and q[3]>0 and q[0]!=rt:
            d['Rs']=1.18*abs(q[0]-rt)/(w+q[3])
    left,right=rt-2*w,rt+2*w
    if not xy or left<xy[0][0] or right>xy[-1][0]: return stop(tr('基线范围超出曲线'))
    if any(left<=q[0]<=right for q in others): return stop(tr('基线区有邻峰'))
    sub=[(x,y) for x,y in xy if left<=x<=right]
    n=len(sub)//20
    if n<3: return stop(tr('采样不足'))
    a,b=[sum(y for x,y in seg)/n for seg in (sub[:n],sub[-n:])]
    def base(x): return a+(b-a)*(x-left-.1*w)/(3.8*w)
    z=[(x,y-base(x)) for x,y in sub]
    top,height=max(z,key=lambda t:t[1])
    if abs(top-rt)>.25*w or height<=0: return stop(tr('峰顶不匹配'))
    noise=max(abs(y) for x,y in z[:n]+z[-n:])
    lines={'基线':[(left,base(left)),(right,base(right))],
           '峰高':[(top,base(top)),(top,base(top)+height)]}
    d.update(lines=lines,top=top)
    notes=[f'{tr('基线区 ')}{left:.4f}–{right:.4f} min']
    for pct,key in [(5,'W5'),(10,'As'),(50,'W50')]:
        level=pct*.01*height
        if noise>=level:
            notes.append(f'{pct}{tr('% 端点噪声过大')}')
            continue
        crosses=[x+(u-x)*(level-y)/(v-y) for (x,y),(u,v) in zip(z,z[1:]) if (y<level)!=(v<level)]
        if len(crosses)!=2 or not crosses[0]<top<crosses[1]:
            notes.append(f'{pct}{tr('% 交点不唯一或缺失')}')
            continue
        l,h=crosses
        lines[str(pct)+'%']=[(x,base(x)+level) for x in crosses]
        d[key]=(h-top)/(top-l) if pct==10 else h-l
        if pct==5:
            d['T5']=(h-l)/(2*(top-l))
            notes.append(f'{tr('5% 交点 ')}{l:.4f} / {h:.4f} min')
    return stop('，'.join(notes))

def fmt(x):
    return '—' if x is None else f'{x:.4f}'.rstrip('0').rstrip('.')

def plot(fig,r,rows,view,metric,toggles):
    ax=fig.subplots()
    ax.grid(axis='y',alpha=.18)
    if view=='单峰测量':
        d=analyze(r)
        p=r['peak']
        ax.set(xlabel=tr('时间 / min'),ylabel='UV / mAU',title=r['name']+tr('   |   UV 测量    T₅ ')+fmt(d['T5'])+'    As '+fmt(d['As']))
        sub=r['xy']
        if p and p[3] and p[3]>0:
            sub=[(x,y) for x,y in sub if abs(x-p[0])<=2.25*p[3]]
        if sub: ax.plot(*zip(*sub),color='#00766c',lw=1.6)
        for k,color in zip(toggles,['#71839a','#174574','#ce542a','#8e50b0','#107bc3']):
            line=d.get('lines',{}).get(k)
            if line and toggles[k].get():
                ax.plot(*zip(*line),'o--',ms=4,color=color,label=tr(k))
        if ax.get_legend_handles_labels()[0]: ax.legend(frameon=False,loc='upper right',ncol=2)
        if d['T5'] is None: ax.text(.02,.94,d['reason'],transform=ax.transAxes,va='top',wrap=True)
        return
    byvol=view=='按体积'
    method=view=='新旧方法'
    groups={}
    for s in rows:
        g,c,v,b=s['meta']
        if not s['use'] or not v or not c: continue
        if method and (g[0]!=r['meta'][0][0] or v!=r['meta'][2]): continue
        value=s['peak'][3] if metric=='W05' else analyze(s)[metric]
        if value is None: continue
        series=(g[0]+s['actual'])+' · '+(c+' µg/mL' if byvol else v+' µL')
        groups.setdefault(series,[]).append((float(v if byvol else c),value))
    if method:
        common=set.intersection(*[{x for x,y in pts} for pts in groups.values()]) if len(groups)==2 else set()
        groups={k:[pt for pt in pts if pt[0] in common] for k,pts in groups.items()} if common else {}
    for label,pts in sorted(groups.items()):
        ax.scatter(*zip(*pts),label=f'{label} (n={len(pts)})',s=32)
    ax.set(xlabel=tr('体积 / µL') if byvol else tr('浓度 / µg/mL'),ylabel=metric+(' / min' if metric.startswith('W') else ''),
           title=tr(view)+tr('  ·  当前筛选内有效针，图例按样品状态与实际方法分组'))
    if groups: ax.legend(fontsize=8,frameon=False,ncol=2)
    else: ax.text(.5,.5,tr('无匹配数据，请保留两种方法及相同浓度') if method else tr('当前条件无有效测量值'),transform=ax.transAxes,ha='center')

