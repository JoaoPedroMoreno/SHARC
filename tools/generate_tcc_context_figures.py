"""Presentation-only copies: original PDF plots + vector context bands.

Run with Python and the repository dependencies. No simulator entry point or
statistical analysis is executed. Original drawing functions are reused where
only PNG sources exist; all their output destinations are isolated below OUT.
"""
import logging
import sys
from pathlib import Path
import io
import csv
import json
import hashlib
import importlib.util
import math

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '.venv/Lib/site-packages'))
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.figure import Figure
from matplotlib.patches import Polygon, Rectangle, Arc, FancyArrowPatch, RegularPolygon
from matplotlib.lines import Line2D
from pypdf import PdfReader, PdfWriter, Transformation
import pypdfium2 as pdfium
from PIL import Image, ImageOps, ImageDraw

OUT = ROOT / 'figuras/revisao_contexto_20261127'
S07 = ROOT / 'sharc/campaigns/07_TCC2_DC_MSS_to_FS/plots/sintese_artigo'
RISK = ROOT / 'reports/risco_angular_campanha07'
PERF = ROOT / 'reports/desempenho_campanha08'
INK, BLUE, GREY = '#354650', '#287499', '#8999a3'
SAVE = Figure.savefig
SOURCES = {}
MAPPING = []


def track(path):
    path = Path(path)
    SOURCES[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
    return path


def module(name, path):
    track(path)
    spec = importlib.util.spec_from_file_location(name, path)
    obj = importlib.util.module_from_spec(spec)
    sys.modules[name] = obj
    spec.loader.exec_module(obj)
    return obj


def buffer_pdf(fig, **kwargs):
    buffer = io.BytesIO()
    SAVE(fig, buffer, format='pdf', facecolor='white', **kwargs)
    return buffer.getvalue()


def render(path, scale=400/72):
    doc = pdfium.PdfDocument(str(path))
    page = doc[0]
    bitmap = page.render(scale=scale)
    image = bitmap.to_pil().convert('RGB')
    image.save(path.with_suffix('.png'), dpi=(400,400))
    preview = image.copy()
    preview.thumbnail((1500,1500))
    preview.save(OUT / 'previas' / (path.stem+'.png'))
    bitmap.close()
    page.close()
    doc.close()


def arrow(ax, p, q, color=INK, width=1, style='-|>'):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle=style, mutation_scale=9,
                               lw=width, color=color, shrinkA=0, shrinkB=0))


def satellite_icon(ax, x, y, s=1):
    for dx in [-.30,.30]:
        ax.add_patch(Rectangle((x+dx*s-.12*s,y-.095*s),.24*s,.19*s,
                               fc='#dcecf3',ec=BLUE,lw=.8))
        ax.plot([x+dx*s]*2,[y-.095*s,y+.095*s],color=BLUE,lw=.5)
    ax.add_patch(Rectangle((x-.13*s,y-.11*s),.26*s,.22*s,fc='white',ec=INK,lw=.8))


def icon(ax, kind):
    ax.set(xlim=(0,1),ylim=(0,1),aspect='equal');ax.axis('off')
    if kind=='orbit':
        ax.add_patch(Arc((.5,.47),.83,.49,theta1=0,theta2=330,color=GREY,lw=.9))
        satellite_icon(ax,.52,.66,.82)
    elif kind=='load':
        for i,h in enumerate([.23,.40,.57]):
            ax.add_patch(Rectangle((.15+i*.25,.2),.16,h,ec=BLUE,fc='#dcecf3',lw=.9))
        ax.plot([.12,.88],[.18,.18],color=INK,lw=.8)
    elif kind=='fs':
        ax.plot([.5,.5],[.18,.52],color=INK,lw=1)
        ax.plot([.26,.73],[.15,.15],color=INK,lw=.9)
        ax.add_patch(Arc((.55,.65),.65,.42,theta1=155,theta2=320,color=BLUE,lw=1.2))
        ax.plot([.3,.62],[.55,.77],color=INK,lw=.8)
        ax.plot([.66,.88],[.64,.64],color=GREY,lw=.8)
    elif kind=='pbo':
        ax.add_patch(Rectangle((.42,.12),.28,.76,fc='#dcecf3',ec='none'))
        ax.plot([.40,.45,.40,.43],[.1,.4,.65,.9],color=INK,lw=1.1)
        for x in [.59,.84]:
            ax.add_patch(RegularPolygon((x,.59),6,radius=.10,orientation=np.pi/6,ec=BLUE,fc='none',lw=.6))
        arrow(ax,(.44,.25),(.70,.25),style='<->',width=.7)
        ax.text(.65,.04,r'$D_{\rm border}$',ha='center',fontsize=7,color=INK)
    elif kind=='ho':
        satellite_icon(ax,.27,.73,.48);satellite_icon(ax,.75,.73,.48)
        ax.add_patch(RegularPolygon((.52,.18),6,radius=.12,ec=BLUE,fc='#dcecf3',lw=.8))
        ax.plot([.27,.52],[.61,.3],color=BLUE,lw=.9)
        ax.plot([.75,.52],[.61,.3],color=BLUE,lw=.9,ls='--')
        arrow(ax,(.4,.91),(.62,.91),width=.8)
    else:
        ax.plot([.15,.85],[.4,.4],color=INK,lw=1)
        ax.plot(.5,.4,'D',color=INK,ms=5)


def context_pdf(width, fields, note=''):
    height=90 if note else 76
    with plt.rc_context({'font.family':'serif','font.serif':['Times New Roman','DejaVu Serif'],
                         'mathtext.fontset':'stix','pdf.fonttype':42}):
        fig=plt.figure(figsize=(width/72,height/72))
        n=len(fields)
        for i,(kind,title,detail) in enumerate(fields):
            left=.025+i*.95/n
            ax=fig.add_axes([left,.29 if note else .17,.065,.53])
            icon(ax,kind)
            fig.text(left+.069,.71,title,fontsize=10.5,color=INK,va='center')
            fig.text(left+.069,.46,detail,fontsize=9.5,color=INK,va='center',linespacing=1.25)
        if note:
            fig.text(.5,.105,note,ha='center',va='center',fontsize=8.8,color='#53636d')
        fig.add_artist(Line2D([.025,.975],[.015,.015],transform=fig.transFigure,color='#ccd6dc',lw=.7))
        result=buffer_pdf(fig)
        plt.close(fig)
    return result,height


def contextualize(original, body, fields, source, note=''):
    reader=PdfReader(io.BytesIO(body))
    page=reader.pages[0];w=float(page.mediabox.width);h=float(page.mediabox.height)
    header,extra=context_pdf(w,fields,note)
    writer=PdfWriter();target=writer.add_blank_page(w,h+extra)
    target.merge_page(page)
    target.merge_transformed_page(PdfReader(io.BytesIO(header)).pages[0],Transformation().translate(0,h))
    dest=OUT/(original+'_contexto.pdf')
    with dest.open('wb') as f:writer.write(f)
    render(dest)
    MAPPING.append(dict(original=original+'.png',novo_png=str(dest.with_suffix('.png')),
                        novo_pdf=str(dest),fonte=str(source),
                        parametros='; '.join(title+': '+detail for _,title,detail in fields),nota=note))
    print('GENERATED',dest.stem,flush=True)


def fields(alt='340 / 525 km',fs='20 / 40 m',tech='ho',detail=None):
    return [('orbit','Altitude orbital',alt),('load','Fator de carga','LF = 20% / 50%'),
            ('fs','Antena FS',fs),
            (tech,'PBO geogr\u00e1fico' if tech=='pbo' else 'Handover n\u00e3o temporal',
             detail or (r'$D_{\rm border}$ = 0 a 100 km' if tech=='pbo' else 'HO5 a HO30'))]


def original_pdf_figures():
    for name,tech,detail in [('margem_power_backoff_bootstrap','pbo',r'$D_{\rm border}$ = 0 a 100 km'),
                             ('margem_handover_bootstrap','ho','Refer\u00eancia + HO5 a HO30'),
                             ('ho_mudanca_angulos','ho','Trocas aceitas: HO5 a HO30')]:
        path=track(S07/(name+'.pdf'));track(S07/(name+'.png'))
        contextualize(name,path.read_bytes(),fields(tech=tech,detail=detail),path)
    track(ROOT/'sharc/campaigns/07_TCC2_DC_MSS_to_FS/Scripts/plot_paper_results.py')


def risk_figures():
    mod=module('context_risk',RISK/'figura7_ab_pibic_tcc.py')
    mod.OUT=OUT/'fontes_regeneradas';mod.OUT.mkdir(exist_ok=True)
    for p in [RISK/'sensibilidade_limiar.csv',RISK/'limiares_candidatos.csv']:
        track(p)
    for alt in [340,525]:
        track(RISK/'painel_a_pibic'/f'figura7a_tcc_{alt}km.csv')
        track(RISK/'painel_a_pibic'/f'figura7a_tcc_{alt}km_por_cenario.csv')
    def capture(fig,path,**kwargs):
        alt=340 if '340' in str(path) else 525
        source=RISK/'figura7_ab_pibic'/f'figura7_tcc_{alt}km.png'
        track(source)
        context=fields(alt=f'{alt} km',detail='Estado inicial, antes do HO')
        note='Avalia\u00e7\u00e3o: 5.000 snapshots/cen\u00e1rio; m\u00e9dias entre cen\u00e1rios. Limiar selecionado em outros 5.000.'
        contextualize(f'ho_indicador_{alt}km',buffer_pdf(fig,bbox_inches='tight'),context,source,note)
    Figure.savefig=capture
    try:mod.main()
    finally:Figure.savefig=SAVE


def performance_figures():
    sys.path.insert(0,str(PERF))
    groups=module('context_groups',PERF/'plot_grupos_pareados.py')
    data=track(PERF/'grupos_pareados/csvs/metricas_grupos_completas.csv')
    groups.save_csv=lambda *args,**kwargs: None
    def capture(fig,path,**kwargs):
        name=Path(path).stem
        if name.endswith('FS20'):return
        if name=='03_panorama_global':
            context=fields(fs='20 m',detail='HO5 a HO30')
            context += [('pbo','Refer\u00eancia + PBO',r'$D_{\rm border}$ = 0 a 100 km')]
        elif name.startswith('compromisso'):
            context=fields(fs='40 m',detail='Refer\u00eancia + HO5 a HO30')
            context += [('pbo','PBO',r'$D_{\rm border}$ = 10 a 100 km')]
        else:
            tech='pbo' if 'PBO' in name else 'ho'
            context=fields(fs='20 m',tech=tech,detail=(r'$D_{\rm border}$ = 10 a 100 km' if tech=='pbo' else 'HO5 a HO30'))
        source=(PERF/'pngs' if name.startswith('compromisso') else PERF/'grupos_pareados')/(name+'.png')
        track(source)
        contextualize(name,buffer_pdf(fig,bbox_inches='tight',pad_inches=.08),context,source)
    with plt.rc_context({'font.family':'serif','font.serif':['Times New Roman','DejaVu Serif'],
                         'mathtext.fontset':'stix','font.size':13,'axes.labelsize':14,
                         'axes.titlesize':14,'xtick.labelsize':12,'ytick.labelsize':12,
                         'pdf.fonttype':42}):
        Figure.savefig=capture
        try:
            d=pd.read_csv(data)
            groups.group_figure(d,'PBO');groups.group_figure(d,'HO')
            track(PERF/'metricas.csv');groups.global_figure()
            trade=module('context_trade',PERF/'graficos.py')
            trade.save_csv=lambda *args,**kwargs: None
            track(PERF/'compromisso.csv')
            plt.rcParams.update({'font.size':14,'axes.labelsize':15,'axes.titlesize':14,
                                 'legend.fontsize':13,'axes.linewidth':1})
            trade.tradeoff()
        finally:Figure.savefig=SAVE


def integration():
    import generate_tcc_angular_geometry as geo
    from tcc_diagram_primitives import ground_plane,service_mesh,ue_dot,fs_on_ground,SATELLITE_TILT
    from matplotlib.transforms import Affine2D
    track(ROOT/'tools/generate_tcc_angular_geometry.py')
    track(ROOT/'tools/tcc_diagram_primitives.py')
    track(ROOT/'tools/generate_tcc_handover_flowchart.py')
    with plt.rc_context({'font.family':'DejaVu Sans','mathtext.fontset':'dejavusans',
                         'pdf.fonttype':42,'svg.fonttype':'none'}):
        fig=plt.figure(figsize=(14,9.5))
        ax=fig.add_axes([.015,.09,.48,.84]);bx=fig.add_axes([.525,.055,.46,.9])
        ax.set(xlim=(0,20),ylim=(0,19),aspect='equal');ax.axis('off')
        bx.set(xlim=(0,12),ylim=(0,18));bx.axis('off')
        fig.add_artist(Line2D([.51,.51],[.08,.94],transform=fig.transFigure,lw=.7,color='#ccd6dc'))
        fig.text(.025,.965,'(a) Geometria dos enlaces',fontsize=15,color=INK)
        fig.text(.53,.965,'(b) Agrega\u00e7\u00e3o e decis\u00e3o por snapshot',fontsize=15,color=INK)
        tr=Affine2D().scale(1,.5).skew_deg(14,0).translate(0,3.0)
        ground_plane(ax,tr,(1,-3,19,4))
        center=np.array([10.,0.])
        for key,c,vertices,_ in service_mesh((1,-3,12.5,4),center):
            ax.add_patch(Polygon(tr.transform(vertices),fc='#dcecf3' if key==(0,0) else '#f5f8fa',
                                 ec=BLUE if key==(0,0) else '#cbd6dd',lw=.7,zorder=3))
        border=tr.transform([[12.5,-3],[12.5,4]])
        ax.plot(*border.T,color=INK,lw=1.3,zorder=5)
        cell=tr.transform(center)
        ue_dot(ax,tr.transform(center+[.35,.3]),'#235d7d',size=23)
        rx,bore=fs_on_ground(ax,tr.transform([16.5,0]),height=2.2)
        tx=geo.style.satellite(ax,5.2,14.5,width=4.2,tilt_deg=SATELLITE_TILT)
        geo.arrow(ax,tx,cell,BLUE,width=1.5)
        geo.arrow(ax,tx,rx,GREY,dashed=True,width=1.2)
        geo.arrow(ax,rx,rx+bore*5.0,INK,width=1.2)
        geo.angle(ax,tx,cell,rx,2.7,r'$\psi_{\rm TX}$',3.3)
        geo.angle(ax,rx,rx+bore,tx,2.4,r'$\psi_{\rm RX}$',3.0)
        other=geo.style.satellite(ax,16.0,14.5,width=3.4,tilt_deg=SATELLITE_TILT)
        for c in [[4,1.2],[6,-1.2]]:
            dest=tr.transform(c)
            ax.plot([other[0],dest[0]],[other[1],dest[1]],color=BLUE,lw=.9,alpha=.5,zorder=2)
            ue_dot(ax,tr.transform(np.array(c)+[.2,-.2]),'#235d7d',size=16)
        ax.plot([other[0],rx[0]],[other[1],rx[1]],color=GREY,lw=1.1,ls='--',zorder=2)
        labels=[(5.2,16.1,'Sat\u00e9lite LEO',13,INK),
                (16,16.1,'Outros feixes ativos',13,INK),
                (4.3,9,'Eixo do feixe\npara o centro da c\u00e9lula',12,BLUE),
                (16.6,9,'Dire\u00e7\u00f5es\ninterferentes',12,GREY),
                (5.0,5.6,'Apontamento fixo do FS',12,INK),
                (6.8,.8,'Regi\u00e3o de atendimento',12,INK),
                (16.2,.8,'Territ\u00f3rio do FS\nsem atendimento',12,INK),
                (12.4,1.5,'Fronteira',11,INK)]
        for x,y,t,s,c in labels:ax.text(x,y,t,fontsize=s,color=c,ha='center',va='center',linespacing=1.3,zorder=40)
        ax.text(17.7,2.2,'FS',fontsize=12,color=INK)
        ax.text(9.8,2.0,'UE',fontsize=10,color=BLUE)
        nodes=[]
        def box(x,y,w,h,title,body='',size=14):
            patch=Rectangle((x-w/2,y-h/2),w,h,fc='white',ec=INK,lw=1)
            bx.add_patch(patch)
            offset = .46 if '\n' in body else .25
            bx.text(x,y+(offset if body else 0),title,ha='center',va='center',fontsize=size,
                    color=BLUE,linespacing=1.25)
            if body:bx.text(x,y-.30,body,ha='center',va='center',fontsize=13,color=INK,linespacing=1.35)
            nodes.append(patch)
        box(6,15.7,10.8,1.45,'Contribui\u00e7\u00f5es dos feixes ativos',
            r'$I_1,\ I_2,\ldots,I_n\ [\mathrm{dBm}]\quad\longrightarrow\quad i_i=10^{I_i/10}\ [\mathrm{mW}]$')
        arrow(bx,(6,14.975),(6,14.45))
        box(6,13.7,10.8,1.5,r'Soma linear: $i_{\rm agg}=\sum i_i\ [\mathrm{mW}]$',
            r'$I_{\rm agg}=10\log_{10}(i_{\rm agg}/1\,\mathrm{mW})\ [\mathrm{dBm}]$')
        arrow(bx,(6,12.95),(6,12.4))
        box(6,11.8,10.8,1.2,r'$\mathrm{INR}=I_{\rm agg,dBm}-N_{\rm FS,dBm}$',
            'INR deste snapshot; n\u00e3o INR$_{20\\%}$')
        arrow(bx,(6,11.2),(6,10.7))
        bx.add_patch(Polygon([(6,10.7),(8.9,9.65),(6,8.6),(3.1,9.65)],fc='#f3f8fb',ec=BLUE,lw=1.1))
        bx.text(6,9.65,'INR > \u22126 dB?',ha='center',va='center',fontsize=13,color=INK)
        arrow(bx,(8.9,9.65),(10.5,9.65));bx.text(9.7,10.0,'N\u00e3o',fontsize=10,ha='center')
        box(10.5,8.85,2.6,.95,'Manter','associa\u00e7\u00e3o',size=12)
        arrow(bx,(10.5,9.65),(10.5,9.325))
        arrow(bx,(6,8.6),(6,7.9));bx.text(6.2,8.25,'Sim',fontsize=10)
        box(5,7.05,8.8,1.7,'Buscar alternativas eleg\u00edveis',
            'Maiores contribuintes; servi\u00e7o e recursos\nAceitar redu\u00e7\u00e3o individual e agregada',size=14)
        arrow(bx,(5,6.2),(5,5.65));bx.text(5.2,5.9,'Troca aceita',fontsize=10)
        box(5,4.85,8.8,1.6,'Atualizar e recalcular a INR',
            r'$i_{\rm agg}^{(r+1)}=i_{\rm agg}^{(r)}-i_{\rm original}^{(r)}+i_{\rm candidato}^{(r)}$',size=14)
        bx.plot([.6,.25,.25,3.1],[4.85,4.85,9.65,9.65],color=INK,lw=1)
        arrow(bx,(.25,9.65),(3.1,9.65))
        bx.text(6,2.85,'Sem alternativa vantajosa, busca esgotada\nou limite atingido: manter o estado obtido\ne encerrar a busca.',
                ha='center',va='center',fontsize=13,color=INK,linespacing=1.45)
        bx.plot([9.4,11.4,11.4],[7.05,7.05,3.5],color=GREY,lw=.9)
        arrow(bx,(11.4,3.5),(10.4,3.1),color=GREY,width=.9)
        name='fig_integracao_geometria_inr_handover'
        SAVE(fig,OUT/(name+'.pdf'),bbox_inches='tight',pad_inches=.08)
        SAVE(fig,OUT/(name+'.svg'),bbox_inches='tight',pad_inches=.08)
        plt.close(fig);render(OUT/(name+'.pdf'))


def contact_sheet():
    paths=list((OUT/'previas').glob('*.png'))
    canvas=Image.new('RGB',(1600,math.ceil(len(paths)/2)*650),'#edf0f2')
    draw=ImageDraw.Draw(canvas)
    for i,p in enumerate(paths):
        im=Image.open(p).convert('RGB');im.thumbnail((770,600))
        x=(i%2)*800+(800-im.width)//2;y=(i//2)*650+30
        canvas.paste(im,(x,y));draw.text(((i%2)*800+12,(i//2)*650+8),p.stem,fill='#354650')
    canvas.save(OUT/'prancha_contexto.png')


def main():
    OUT.mkdir(exist_ok=True);(OUT/'previas').mkdir(exist_ok=True)
    original_pdf_figures();risk_figures();performance_figures();integration()
    with (OUT/'mapa_arquivos_e_parametros.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(MAPPING[0]));writer.writeheader();writer.writerows(MAPPING)
    assert len(MAPPING)==9
    for p,digest in SOURCES.items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==digest,p
    (OUT/'validacao_fontes.json').write_text(json.dumps(dict(sources_sha256=SOURCES,
         originals_unchanged=True,plots=9,diagram=1,source_data_recomputed=False),indent=2),encoding='utf-8')
    contact_sheet()
    print('DONE',OUT,flush=True)


if __name__=='__main__':main()
