"""Second visual revision; reuses approved TCC hardware and original plots."""
import generate_tcc_context_figures as base
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Rectangle, Arc
from matplotlib.lines import Line2D
from shapely.geometry import Polygon as Shape
import latincom_visual_style as visual
from tcc_diagram_primitives import fs_asset, fs_on_ground, service_mesh, SATELLITE_TILT

base.OUT = base.ROOT / 'figuras/revisao_contexto_20261127_v2'
BLUE, INK, GREY = base.BLUE, base.INK, base.GREY


def sat(ax,x,y,w):
    return visual.satellite(ax,x,y,width=w,tilt_deg=SATELLITE_TILT)


def icon(ax,kind):
    ax.set(xlim=(0,1),ylim=(0,1),aspect='equal');ax.axis('off')
    if kind=='orbit':
        ax.add_patch(Arc((.5,.4),.88,.45,theta1=5,theta2=320,color='#bac7cf',lw=.7))
        sat(ax,.52,.65,1.0)
    elif kind=='fs':
        _,pixels,_=fs_asset()
        h,w=pixels.shape[:2];ww=.82*w/h
        ax.imshow(pixels,extent=(.5-ww/2,.5+ww/2,.06,.88),interpolation='lanczos')
    elif kind in ['pbo','load']:
        from matplotlib.transforms import Affine2D
        trans=Affine2D().scale(.9,.66).skew_deg(12,0).translate(.02,.2)
        pbo_cells=[]
        for key,c,verts,_ in service_mesh((0,0,1,.85),radius=.17):
            if kind=='pbo' and c[0]<.25:
                continue
            active=(key[0]+key[1])%3!=0
            if kind=='pbo':
                fc='#dcecf3' if c[0]>.45 else '#f6dfcd'
                pbo_cells.append(Shape(verts))
            else:fc='#dcecf3' if active else '#f6f9fb'
            ax.add_patch(Polygon(trans.transform(verts),fc=fc,ec='#9fb7c4',lw=.45))
            if kind=='load' and active and 0<c[0]<1 and 0<c[1]<.85:
                p=trans.transform(c+[.03,.01]);ax.plot(*p,'.',color='#235d7d',ms=2)
        if kind=='pbo':
            from shapely.ops import unary_union
            outline=np.asarray(unary_union(pbo_cells).exterior.coords)
            for a,b in zip(outline[:-1],outline[1:]):
                if max(a[0],b[0])<=.255+1e-8 and not (abs(a[1]-b[1])<1e-8):
                    edge=trans.transform([a,b])
                    ax.plot(*edge.T,color=INK,lw=.9,zorder=5)
            # Span the first (orange) column, using its actual projected edges.
            ends=trans.transform([[.085,0],[.425,0]])
            base.arrow(ax,(ends[0,0],.12),(ends[1,0],.12),width=.7,style='<->')
    elif kind=='ho':
        a=sat(ax,.24,.78,.53);b=sat(ax,.78,.78,.53)
        cell=np.array([.51,.19]);r=.13
        ax.add_patch(Polygon(cell+r*np.column_stack([np.cos(np.arange(6)*np.pi/3),.55*np.sin(np.arange(6)*np.pi/3)]),fc='#dcecf3',ec=BLUE,lw=.6))
        ax.plot([a[0],cell[0]],[a[1],cell[1]],color=BLUE,lw=.8)
        ax.plot([b[0],cell[0]],[b[1],cell[1]],color=BLUE,lw=.8,ls='--')
        base.arrow(ax,(.42,.92),(.61,.92),width=.6)


def integration():
    with plt.rc_context({'font.family':'DejaVu Sans','mathtext.fontset':'dejavusans','pdf.fonttype':42,'svg.fonttype':'none'}):
        fig=plt.figure(figsize=(14,10.8))
        left=fig.add_axes([.015,.045,.49,.87]);right=fig.add_axes([.535,.045,.45,.87])
        left.set(xlim=(0,21),ylim=(0,23),aspect='equal');left.axis('off')
        right.set(xlim=(0,12),ylim=(0,23));right.axis('off')
        fig.text(.03,.95,'(a) Geometria dos enlaces',color=INK,fontsize=16)
        fig.text(.54,.95,'(b) Forma\u00e7\u00e3o da INR e busca de handover',color=INK,fontsize=16)
        fig.add_artist(Line2D([.52,.52],[.06,.93],transform=fig.transFigure,color='#d7dfe4',lw=.7))
        labels=[]
        def text(ax,x,y,t,size=13,color=INK,ha='center'):
            p=ax.text(x,y,t,ha=ha,va='center',fontsize=size,color=color,linespacing=1.35,zorder=50,
                      bbox=dict(fc='white',ec='none',alpha=.96,pad=1.8))
            labels.append(p);return p
        # Continuous border and hexagonal mesh clipped to the service side.
        y=np.linspace(2.7,10.6,100)
        x=13.7+.15*(y-2.7)+.28*np.sin(1.15*y)
        border=np.column_stack([x,y])
        plane=np.array([[1,2.7],[19.1,2.7],[20.0,10.6],[1.9,10.6]])
        left.add_patch(Polygon(plane,fc='#f2f6f5',ec='#b3c2be',lw=.8,zorder=1))
        left._tcc_ground_planes=[plane]
        service=Shape(np.vstack([[1,2.7],border,[1.9,10.6]]))
        step=np.sqrt(3)*1.05
        centers=[np.array([6.5,4.5]),np.array([8.075,4.5+1.5*step]),np.array([11.225,4.5+1.5*step])]
        for _,c,vertices,poly in service_mesh((1,2.7,20,10.6),anchor=centers[0],radius=1.05):
            cut=poly.intersection(service)
            if cut.is_empty or cut.area<1e-7:continue
            left.add_patch(Polygon(np.asarray(cut.exterior.coords),fc='#f7fafb',ec='#c4d2da',lw=.6,zorder=2))
        feeds=[sat(left,3.6,18.2,4.1),sat(left,10.,20.7,3.6),sat(left,17.1,18.4,3.6)]
        for i,(feed,c) in enumerate(zip(feeds,centers)):
            angles=np.arange(6)*np.pi/3
            verts=c+1.05*np.column_stack([np.cos(angles),np.sin(angles)])
            left.add_patch(Polygon(verts,fc='#dcecf3',ec=BLUE,lw=.8,zorder=4))
            left.add_patch(Polygon([feed,c+[-1.0,0],c+[1.0,0]],fc=BLUE,alpha=.085,ec='none',zorder=3))
            left.plot([feed[0],c[0]],[feed[1],c[1]],color=BLUE,lw=1.2,zorder=5)
            ue=c+[.32,-.25];left.plot(*ue,'o',ms=4,color='#235d7d',zorder=6)
        left.plot(*border.T,color=INK,lw=1.2,zorder=5)
        rx,bore=fs_on_ground(left,np.array([17.5,4.1]),height=2.3)
        for i,feed in enumerate(feeds):
            left.plot([feed[0],rx[0]],[feed[1],rx[1]],color=GREY,lw=1.2 if i==0 else .8,
                      ls=(0,(4,4)),alpha=1 if i==0 else .65,zorder=4)
        base.arrow(left,rx,rx+bore*4.1,width=1.2)
        def angle(o,a,b,r,label,lr):
            va=np.asarray(a)-o;vb=np.asarray(b)-o
            t1=np.arctan2(va[1],va[0]);t2=t1+(np.arctan2(vb[1],vb[0])-t1+np.pi)%(2*np.pi)-np.pi
            lo,hi=sorted([t1,t2]);mid=(lo+hi)/2
            left.add_patch(Arc(o,2*r,2*r,theta1=np.degrees(lo),theta2=np.degrees(hi),color=BLUE,lw=1.5,zorder=8))
            p=o+lr*np.array([np.cos(mid),np.sin(mid)]);text(left,*p,label,size=17,color=BLUE)
        angle(feeds[0],centers[0],rx,2.5,r'$\psi_{\rm TX}$',3.2)
        angle(rx,rx+bore,feeds[0],2.1,r'$\psi_{\rm RX}$',2.8)
        text(left,3.6,20.0,'Sat\u00e9lite LEO',14)
        text(left,15.5,21.7,'Outros sat\u00e9lites LEO',14)
        text(left,2.5,12.8,'Eixo do feixe',12,color=BLUE)
        text(left,18.5,12.7,'Caminhos\ninterferentes',12,color=GREY)
        text(left,7.,2.0,'\u00c1rea de atendimento',13)
        text(left,17.8,2.0,'Territ\u00f3rio do FS\nsem atendimento',12)
        text(left,17.8,7.1,'Receptor FS',12)
        text(left,10.6,5.2,'Apontamento\nfixo',11)
        text(left,4.2,6.5,'Centro\nda c\u00e9lula',11)
        left.plot(*centers[0],'.',color=INK,ms=5,zorder=8)
        base.arrow(left,(5.0,6.0),centers[0],width=.7)
        text(left,19.0,10.9,'Fronteira',11)
        base.arrow(left,(17.7,10.8),border[-1]+[.1,.1],width=.7)
        text(left,6.9,3.6,'UE',10,color=BLUE)
        # Contributions remain separate until the linear-power summation.
        def box(x,y,w,h,t,size=13,blue=False):
            right.add_patch(Rectangle((x-w/2,y-h/2),w,h,fc='#f4f8fa' if blue else 'white',ec=INK,lw=.9,zorder=2))
            p=right.text(x,y,t,ha='center',va='center',fontsize=size,color=BLUE if blue else INK,
                         linespacing=1.35,zorder=4);labels.append(p)
        xs=[2,6,10]
        for j,(xx,sub) in enumerate(zip(xs,['1','2','n'])):
            box(xx,21,2.8,.85,f'Feixe {sub} ativo',12,True)
            base.arrow(right,(xx,20.575),(xx,20.15))
            box(xx,19.7,2.8,.85,r'$I_'+sub+r'\ [\mathrm{dBm}]$',14)
            base.arrow(right,(xx,19.275),(xx,18.8))
        box(6,18.3,10.8,.95,'Convers\u00e3o para pot\u00eancia linear (mW)',14,True)
        for xx,sub in zip(xs,['1','2','n']):
            base.arrow(right,(xx,17.825),(xx,17.35))
            box(xx,16.85,2.8,.95,r'$i_'+sub+r'=10^{I_'+sub+r'/10}$',14)
            right.plot([xx,xx],[16.375,15.9],color=INK,lw=1)
        right.plot([2,10],[15.9,15.9],color=INK,lw=1)
        base.arrow(right,(6,15.9),(6,15.4))
        box(6,14.7,10.8,1.4,r'Soma linear: $i_{\rm agg}=\sum_i i_i\ [\mathrm{mW}]$',14,True)
        base.arrow(right,(6,14),(6,13.55))
        box(6,13.0,10.8,1.05,r'$I_{\rm agg}=10\log_{10}(i_{\rm agg}/1\,\mathrm{mW})\ [\mathrm{dBm}]$',14)
        base.arrow(right,(6,12.475),(6,12.1))
        box(6,11.4,10.8,1.4,r'$\mathrm{INR}=I_{\rm agg,dBm}-N_{\rm FS,dBm}$'+'\nINR do snapshot, n\u00e3o INR$_{20\\%}$',12)
        base.arrow(right,(6,10.7),(6,10.3))
        right.add_patch(Polygon([[6,10.3],[9,9.3],[6,8.3],[3,9.3]],fc='#f4f8fa',ec=BLUE,lw=1.1,zorder=2))
        right.text(6,9.3,'INR > \u22126 dB?',ha='center',va='center',fontsize=14,color=INK)
        right.plot([3,2,2],[9.3,9.3,7.8],color=INK,lw=1)
        base.arrow(right,(2,7.8),(2,7.4));text(right,2.2,8.3,'Sim',11,ha='left')
        right.plot([9,10.3,10.3],[9.3,9.3,7.8],color=INK,lw=1)
        base.arrow(right,(10.3,7.8),(10.3,7.4));text(right,10.5,8.3,'N\u00e3o',11,ha='left')
        box(3.6,6.65,6.7,1.5,'Buscar sat\u00e9lites eleg\u00edveis\nAceitar somente redu\u00e7\u00e3o\nindividual e agregada',12,True)
        box(10.3,6.65,2.9,1.5,'Manter\nassocia\u00e7\u00e3o',12)
        base.arrow(right,(3.6,5.9),(3.6,5.35));text(right,3.8,5.6,'Troca aceita',10,ha='left')
        box(6,4.65,11.3,1.4,r'$i_{\rm agg}^{(r+1)}=i_{\rm agg}^{(r)}-i_{\rm original}^{(r)}+i_{\rm candidato}^{(r)}$',14)
        base.arrow(right,(6,3.95),(6,3.4))
        box(6,2.9,11.3,.95,'Recalcular a INR e verificar a parada',12,True)
        text(right,6,1.35,'Sem alternativa vantajosa, busca esgotada ou limite atingido:\nencerrar com a associa\u00e7\u00e3o obtida.',10.5)
        fig.canvas.draw()
        renderer=fig.canvas.get_renderer()
        # Inspect labels in display coordinates, including cross-panel collisions.
        overlaps=[]
        for i,a in enumerate(labels):
            for b in labels[i+1:]:
                if a.get_window_extent(renderer).overlaps(b.get_window_extent(renderer)):
                    overlaps.append((a.get_text(),b.get_text()))
        if overlaps:raise ValueError(overlaps)
        name='fig_integracao_geometria_inr_handover'
        for suffix in ['pdf','svg']:
            base.SAVE(fig,base.OUT/(name+'.'+suffix),bbox_inches='tight',pad_inches=.10)
        plt.close(fig);base.render(base.OUT/(name+'.pdf'))


if __name__=='__main__':
    base.icon=icon
    base.integration=integration
    base.main()
