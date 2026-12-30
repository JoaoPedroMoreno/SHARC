from indicadores import HERE,CSV,NAMES,alts,pd,np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter,MultipleLocator
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

B,O,T,R,G='#0072B2','#D55E00','#00856A','#AF334E','#48535B'
plt.rcParams.update({'font.size':14,'axes.titlesize':15,'axes.labelsize':14,
    'xtick.labelsize':12,'ytick.labelsize':12,'axes.linewidth':1.1,
    'pdf.fonttype':42,'axes.formatter.useoffset':False,'lines.linewidth':2.2,
    'path.simplify':False,'mathtext.fontset':'dejavusans'})
def fmt(v,n=2):
    return f'{v:.{n}f}'.replace('.',',').replace('-','−')
def data(i):
    return pd.read_csv(CSV/((NAMES[i] if isinstance(i,int) else i)+'.csv'))
def line(c,s,ls='-',marker=None):
    return Line2D([],[],color=c,label=s,ls=ls,marker=marker)
def layout(n=1,height=None):
    f,a=plt.subplots(n,2,figsize=(12,height or (5.8 if n==1 else 8.35)))
    for ax in a.flat:
        ax.set_axisbelow(True)
        ax.grid(alpha=.23)
        ax.minorticks_on()
        ax.tick_params(which='both',direction='in',top=True,right=True)
        for axis in [ax.xaxis,ax.yaxis]:
            axis.set_major_formatter(FuncFormatter(lambda x,p:f'{x:g}'.replace('.',',').replace('-','−')))
    return f,a
def title(ax,i,s):
    ax.set_title(f'({chr(97+i)})  {s}',loc='left',pad=9)
def finish(f,i,handles=(),nc=3,bottom=.12):
    if handles:f.legend(handles=handles,loc='lower center',ncol=nc,frameon=False,fontsize=12.6,
                        handlelength=2.3,columnspacing=1.4,bbox_to_anchor=(.5,0))
    f.tight_layout(rect=(0,bottom,1,1),pad=.85,h_pad=1.15,w_pad=1.15)
    for ext in ['pdf','png']:f.savefig(HERE/(NAMES[i]+'.'+ext),dpi=360,facecolor='white')
    plt.close(f)
def pbo(ax,lo=10):
    ax.set_xticks(range(lo,101,10))
    ax.set_xlabel(r'Largura do PBO, $D_{\mathrm{border}}$ (km)')
    ax.set_xlim(lo-3,103)
def gh():
    for i in (0,1):
        f,axes=layout()
        d=data(i)
        for j,(ax,h) in enumerate(zip(axes,alts)):
            v=d[d.h==h]
            title(ax,j,f'{h} km  |  LF = 50%')
            pbo(ax)
            if i==0:
                for k,c,m in [('variable',B,'o'),('outage',O,'s')]:
                    key='fixed' if k=='outage' else k
                    ax.fill_between(v.km,v[key+'_lo'],v[key+'_hi'],color=c,alpha=.17,lw=0)
                    ax.plot(v.km,v[k],color=c,marker=m)
                ax.axhline(5,color=G,ls='--',lw=1.6)
                ax.set(ylim=(0,30),ylabel='Probabilidade de outage (%)')
                handles=[line(B,'Afetados em cada largura',marker='o'),line(O,'Grupo fixo do PBO10',marker='s'),
                         line(G,'Limite de 5%','--'),Patch(color=G,alpha=.17,label='IC95%')]
            else:
                handles=[]
                for k,label,c,m in [('sinr','SINR',B,'o'),('snr','SNR',G,'D'),('in_db','I + N',O,'s')]:
                    ax.plot(v.km,v[k],marker=m,color=c,ms=5.5)
                    handles.append(line(c,label,marker=m))
                ax.set(ylim=(-4,4),ylabel='Variação média ante o PBO10 (dB)')
        finish(f,i,handles,len(handles))
def ecdf(ax,d):
    for stage,c,ls in [('referencia',B,'-'),('mitigacao',O,'--')]:
        v=d[d.serie==stage]
        ax.step(np.r_[d.sinr_db.min()-2,v.sinr_db,d.sinr_db.max()+2],np.r_[0,v.cdf_pct,100],
                where='post',color=c,ls=ls,lw=2.1)
    ax.set(xlabel='SINR (dB)',ylabel='Probabilidade acumulada (%)')
def cdfs():
    f,aa=layout()
    d=data(2)
    for j,ax in enumerate(aa):
        title(ax,j,['PBO60  |  525 km, LF = 50%','Primeiros 25% da distribuição'][j])
        ecdf(ax,d)
        ax.set(xlim=[(-18,18),(-16,5)][j],ylim=[(0,101),(0,25)][j])
        ax.axhline(5,color=G,ls='-.',lw=1.4)
        for x,c in [(-10,T),(-6,R)]:
            ax.axvline(x,color=c,ls=':',lw=1.8)
            y=100*(d.query("serie=='mitigacao'").sinr_db<x).mean()
            ax.scatter(x,y,s=60,color=O,edgecolor='white',zorder=5)
            if j:
                ax.annotate(fmt(y)+'%',(x,y),xytext=(10,-6),textcoords='offset points',va='top',
                            color=O,fontweight='bold',bbox=dict(fc='white',ec='none',pad=1))
    finish(f,2,[line(B,'Referência'),line(O,'PBO60','--'),line(T,'−10 dB: eficiência',':'),
                line(R,'−6 dB: outage',':'),line(G,'5%','-.')],5)
    f,aa=layout(2)
    d=data(3)
    for j,h in enumerate(alts):
        v=d[d.altitude_km==h]
        for k,ax in enumerate(aa[:,j]):
            title(ax,j+2*k,f'{h} km  |  '+('Região de outage' if k else 'LF = 50%, FS = 20 m'))
            ecdf(ax,v)
            if k:
                ax.set(xlim=(-7.8,-5.35),ylim=(0,.42))
                ax.axvline(-6,color=G,ls=':',lw=1.8)
            else:
                ax.set(xlim=(-8,16),ylim=(0,101))
                ax.axhline(50,color=G,ls=':',lw=1.4)
            for stage,c in [('referencia',B),('mitigacao',O)]:
                w=v[v.serie==stage]
                x,y=(-6,100*(w.sinr_db<-6).mean()) if k else (w.loc[w.cdf_pct>=50,'sinr_db'].iloc[0],50)
                ax.scatter(x,y,s=60,color=c,edgecolor='white',zorder=5)
                shift=(-13,8) if (k and c==B) else ((12,-12) if k else ((13,-15) if c==B else (-13,8)))
                ax.annotate(fmt(y,3)+'%' if k else fmt(x)+' dB',(x,y),xytext=shift,
                        textcoords='offset points',ha='right' if shift[0]<0 else 'left',color=c,fontweight='bold',
                        bbox=dict(fc='white',ec='none',pad=1.2))
    finish(f,3,[line(B,'Referência'),line(O,'HO30','--'),line(G,'Mediana (a, b)  /  −6 dB (c, d)',':')],3,.078)

def transitions():
    f,a=layout(2,7.45)
    d=data(4)
    for i,h in enumerate(alts):
        v=d[d.h==h]
        ax=a[0,i]; ax.set_axis_off()
        title(ax,i,f'{h} km  |  {int(v.total.iloc[0]):,} reassociações'.replace(',',' '))
        tab=ax.table(cellText=[[r.group,str(r.count),fmt(r.pct,3)+'%'] for r in v.itertuples()],
                     colLabels=['Outage no HO30','Registros','Fração'],colWidths=[.49,.24,.27],cellLoc='right',
                     bbox=[0,.02,1,.96])
        tab.auto_set_font_size(False)
        tab.set_fontsize(13)
        for (r,c),cell in tab.get_celld().items():
            cell.set_edgecolor('white')
            cell.set_facecolor(['#DEE6EC','#F3F5F6','#E1F2FA','#FBEDE4','#F3F5F6'][r])
            cell.get_text().set_ha('left' if c==0 else 'right')
            if r==0: cell.get_text().set_weight('bold')
        ax=a[1,i]; title(ax,2+i,'Variação mediana por registro')
        ax.axvline(0,c=G,lw=1)
        for k,c,mark in [(1,B,'o'),(2,O,'s')]:
            for y,key in enumerate(['sinr_db','interference_dbm','rx_power_dbm']):
                val=v.iloc[k]['median_delta_'+key]
                yy=y+(.13 if k==1 else -.13)
                ax.plot([0,val],[yy]*2,c=c)
                ax.plot(val,yy,mark,color=c)
                ax.annotate(fmt(val),(val,yy),xytext=(8 if val>=0 else -8,0),
                    ha='left' if val>=0 else 'right',va='center',textcoords='offset points',color=c,fontsize=12)
        ax.set_yticks([0,1,2],['SINR','Interferência','Sinal'])
        ax.set(xlim=(-3.5,3.5),ylim=(-.48,2.48),xlabel='HO30 − referência (dB)')
    finish(f,4,[line(B,'Saíram de outage',marker='o'),line(O,'Entraram em outage',marker='s')],2,.085)
def trade():
    d=data(5)
    f,aa=layout(2,8.25)
    a,b,c,e=aa.flat
    for j,(ax,label) in enumerate(zip(aa.flat,['Margem do FS (dB)','P5 global (bit/s/Hz)','Outage (%)','Registros afetados (%)'])):
        title(ax,j,label)
        pbo(ax,40)
        ax.axvline(60,c=G,lw=1.6,ls='--')
    a.axhline(0,c='black',lw=1)
    for h,k,m in [('20',B,'o'),('40',O,'s')]:
        a.plot(d.km,d['margin_db'+h],color=k,marker=m)
        a.fill_between(d.km,d['margin_low'+h],d['margin_high'+h],color=k,alpha=.15,lw=0)
    b.plot(d.km,d.p5_se_bps_hz,'o-',color=G)
    c.set_yscale('log')
    c.set_ylim(.35,32)
    c.set_yticks([.5,1,2,5,10,20],['0,5','1','2','5','10','20'])
    c.plot(d.km,d.outage_pct,'o-',color=B)
    c.plot(d.km,d.local_outage_pct,'s-',color=O)
    c.axhline(5,c=G,ls=':',lw=1.3)
    c.set_title('(c)  Outage (%, escala logarítmica)',loc='left')
    e.plot(d.km,d.directly_affected_pct,'o-',color=G)
    finish(f,5,[line(B,'FS 20 m (a) / global (c)',marker='o'),line(O,'FS 40 m (a) / afetados (c)',marker='s'),
        line(G,'PBO60','--'),Patch(color=G,alpha=.17,label='IC95% (a)')],4,.08)
def roc():
    f,aa=layout(1,6.8)
    d=data(6); m=data('M_resumo')
    handles=[]
    for j,(ax,h) in enumerate(zip(aa,alts)):
        title(ax,j,f'{h} km  |  '+(r'$\psi_{\mathrm{RX,min}} < 8{,}5°$' if not j else r'$\psi_{\mathrm{RX,min}} > 11°$'))
        ax.set(xlim=(0,1),ylim=(0,1),xlabel='Falsas ativações (FPR)',ylabel='Detecção (TPR)',aspect='equal')
        ax.plot([0,1],[0,1],ls=':',color=G,lw=1.6)
        for i,(lf,fs,col,ls,marker) in enumerate([(20,20,B,'-','o'),(20,40,'#003459','--','s'),(50,20,O,'-','o'),(50,40,'#721936','--','s')]):
            v=d[(d.h==h)&(d.lf==lf)&(d.fs==fs)]
            r=m[(m.lf_pct==lf)&(m.fs_height_m==fs)].sort_values('altitude_km')
            ax.plot(v.fpr,v.tpr,color=col,ls=ls,lw=3.2 if fs==20 else 1.8,zorder=3 if fs==20 else 4)
            p=r.iloc[j]
            ax.scatter(p.fpr,p.tpr,marker=marker,s=150 if fs==20 else 34,
                       facecolor='white' if fs==20 else col,edgecolor=col,zorder=8,lw=1.7,clip_on=False)
            if j==0:
                handles.append(line(col,f'LF {lf}% · FS {fs} m: '+ ' / '.join(fmt(v,4) for v in r.auc_selected),ls,marker))
    f.legend(handles=handles,loc='lower center',ncol=2,frameon=False,fontsize=12.4,
             title='AUC: 340 km / 525 km     ·     Marcadores: limiares selecionados',title_fontsize=12.5)
    finish(f,6,bottom=.17)
if __name__=='__main__':
    gh(); cdfs(); transitions(); trade(); roc()
