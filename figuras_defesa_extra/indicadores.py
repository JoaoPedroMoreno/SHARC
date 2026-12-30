from extrair import HERE, ROOT, PERF, CACHE, orig, np, pd
import runpy

CSV=HERE/'csvs'
CSV.mkdir(exist_ok=True)
NAMES=['G_outage_grupo_fixo','H_recuperacao_sinr','I_cdf_pbo60','J_cdf_handover','K_transicoes_outage','L_compromisso_pbo','M_curvas_roc']
alts=[340,525]
se='spectral_efficiency_proxy_bps_hz'
def save(name,data):
    pd.DataFrame(data).to_csv(CSV/((NAMES[name] if isinstance(name,int) else name)+'.csv'),index=False,encoding='utf-8-sig')
def read(h,key):
    return pd.read_pickle(CACHE/f'{h}_{key}.pkl')
def q(x,p):
    return np.quantile(x,p,method='inverted_cdf')
def paired(a,b):
    assert a[['snapshot_id','user_id']].equals(b[['snapshot_id','user_id']])
def den(d):
    power=10**(d.interference_dbm/10)+10**(d.noise_dbm/10)
    np.testing.assert_allclose(d.rx_power_dbm-10*np.log10(power),d.sinr_db,atol=1e-8)
    return power
def cluster(d,x):
    return np.bincount(d.snapshot_id.to_numpy(int)-1,weights=np.asarray(x,float),minlength=1000)
def ci(d,x,w):
    num=w@cluster(d,x)
    n=w@cluster(d,np.ones(len(d)))
    return np.quantile(100*num[n>0]/n[n>0],[.025,.975])
def cdf(h,d):
    frames=[]
    for label,key in [('referencia','ref_sinr_db'),('mitigacao','sinr_db')]:
        v,n=np.unique(d[key],return_counts=True)
        frames.append(pd.DataFrame(dict(altitude_km=h,serie=label,sinr_db=v,cdf_pct=100*n.cumsum()/len(d),n=len(d))))
    return pd.concat(frames)
def metrics(d):
    return dict(n=len(d),outage=100*(d.sinr_db<-6).mean(),p5_se=q(d[se],.05),p5_sinr=q(d.sinr_db,.05))
def generate():
    w=orig.weights().astype(float)
    g=pd.read_csv(PERF/'grupos_pareados/csvs/metricas_grupos_completas.csv').query("lf_pct==50 and fs_height_m==20 and group=='afetados'").set_index(['altitude_km','mode','metric'])
    G,H,J,K,T,X,Y,details=[],[],[],[],[],[],[],[]
    for h in alts:
        b=read(h,'PBO10km')
        for x in range(10,101,10):
            m=f'PBO{x}km'
            d=read(h,m)
            paired(b,d)
            v=g.loc[h,m,'outage_pct']
            lo,hi=ci(d,d.sinr_db<-6,w)
            if x==10: np.testing.assert_allclose([lo,hi,metrics(d)['outage']],[v.after_low,v.after_high,v.after])
            G.append(dict(h=h,km=x,variable=v.after,variable_lo=v.after_low,variable_hi=v.after_high,n_variable=v.user_snapshot_records,fixed_lo=lo,fixed_hi=hi,**metrics(d)))
            z=den(d); z0=den(b)
            H.append(dict(h=h,km=x,n=len(d),snr=(d.snr_db-b.snr_db).mean(),max_abs_snr=abs(d.snr_db-b.snr_db).max(),sinr=(d.sinr_db-b.sinr_db).mean(),in_db=(10*np.log10(z/z0)).mean(),db_ratio_linear_means=10*np.log10(z.mean()/z0.mean())))
        d=read(h,'HO30')
        J.append(cdf(h,d))
        a=d.ref_sinr_db.to_numpy(); t=d.sinr_db.to_numpy()
        lost=a<-6; now=t<-6
        lo,hi=ci(d,now.astype(int)-lost.astype(int),w)
        change=q(t,.5)-q(a,.5)
        np.testing.assert_allclose([change,lost.mean()*100,now.mean()*100],[g.loc[h,'HO30','median_sinr_db'].delta,g.loc[h,'HO30','outage_pct'].before,g.loc[h,'HO30','outage_pct'].after])
        Y.append(dict(h=h,n=len(d),ref_med=q(a,.5),ho_med=q(t,.5),delta_med=change,before=lost.mean()*100,after=now.mean()*100,delta_pp=100*(now.mean()-lost.mean()),lo=lo,hi=hi))
        # Detect strict sign changes at observed jumps, skipping ties.
        u=np.unique(np.r_[a,t])
        f0=np.searchsorted(np.sort(a),u,side='right')
        f1=np.searchsorted(np.sort(t),u,side='right')
        idx=np.flatnonzero(f1!=f0)
        for j in np.flatnonzero(np.diff(np.sign((f1-f0)[idx]))):
            i,k=idx[j:j+2]
            X.append(dict(h=h,left=u[i],right=u[k],cdf_ref_left=100*f0[i]/len(a),cdf_ho_left=100*f1[i]/len(a),cdf_ref_right=100*f0[k]/len(a),cdf_ho_right=100*f1[k]/len(a)))
        for label,mask in zip(['Fora em ambos','Saíram','Entraram','Em outage em ambos'],[~lost&~now,lost&~now,~lost&now,lost&now]):
            sub=d.loc[mask].copy()
            row=dict(h=h,group=label,count=len(sub),pct=100*mask.mean(),total=len(d))
            if label in ('Saíram','Entraram'):
                for p in ('','ref_'):
                    sub[p+'distance_km']=10**((sub[p+'desired_path_loss_db']+27.55)/20)/2155/1000
                for key in ['service_elevation_deg','distance_km','rx_power_dbm','interference_dbm','snr_db','sinr_db','desired_tx_gain_dbi']:
                    delta=sub[key]-sub['ref_'+key]
                    sub['delta_'+key]=delta
                    row['median_delta_'+key]=q(delta,.5)
                    row['mean_delta_'+key]=delta.mean()
                sig=sub.delta_rx_power_dbm>0
                inter=sub.delta_interference_dbm<0
                row.update(signal_only=sum(sig&~inter),interference_only=sum(~sig&inter),both=sum(sig&inter),neither=sum(~sig&~inter))
                details.append(sub.assign(h=h,group=label))
            K.append(row)
    for i,table in [(0,G),(1,H),(3,pd.concat(J)),(4,K),('K_individuais',pd.concat(details)),('J_cruzamentos',X),('J_resumo',Y)]:
        save(i,table)
    d=read(525,'fixed60_PBO60km')
    save(2,cdf(525,d))
    I=[]
    for prefix in ['ref_','']:
        x=d[prefix+'sinr_db']; eff=d[prefix+se]
        I.append(dict(stage=prefix or 'PBO60',n=len(x),p5_sinr=q(x,.05),p5_se=q(eff,.05),below10=100*(x<-10).mean(),below6=100*(x<-6).mean(),zero_se=100*(eff==0).mean()))
    save('I_resumo',I)
    for x in [60,70,100]:
        z=read(525,f'fixed60_PBO{x}km')
        paired(d,z)
        T.append(dict(km=x,**metrics(z)))
    save('L_fixo60',T)
    l=pd.read_csv(PERF/'compromisso.csv').query('lf_pct==50 and altitude_km==525')
    rows=[]
    for x in range(40,101,10):
        m=f'PBO{x}km'
        a=l[l['mode']==m].set_index('fs_height_m')
        assert a.complete.all() and (a.margin_snapshots==10000).all()
        row=dict(km=x)
        for fs in (20,40):
            for key in ['margin_db','margin_low','margin_high']: row[key+str(fs)]=a.loc[fs,key]
        for key in ['p5_se_bps_hz','outage_pct','directly_affected_pct']: row[key]=a.loc[20,key]
        for key in ['p5_se_bps_hz','outage_pct']:row['local_'+key]=g.loc[525,m,key].after
        np.testing.assert_allclose(row['directly_affected_pct'],g.loc[525,m,'outage_pct'].group_pct)
        rows.append(row)
    save(5,rows)
    rocdir=ROOT/'reports/risco_angular_campanha07'
    src=runpy.run_path(str(rocdir/'analisar.py'))
    ev=pd.read_csv(rocdir/'observacoes.csv').query("partition=='evaluation'")
    met=pd.read_csv(rocdir/'metricas_por_cenario.csv').query("partition=='evaluation'")
    curves=[]
    for r in met.itertuples():
        z=ev[(ev.altitude_km==r.altitude_km)&(ev.fs_height_m==r.fs_height_m)&(ev.lf_pct==r.lf_pct)]
        assert len(z)==z.snapshot_id.nunique()==5000 and (z.critical==(z.inr_before_db>-6)).all()
        assert (r.direction,r.threshold_deg)==(('<',8.5) if r.altitude_km==340 else ('>',11))
        args=(z.min_rx_active_deg.to_numpy(),z.critical.to_numpy(),r.direction)
        area,c=src['auc_roc'](*args)
        rates=src['metrics'](*args,r.threshold_deg)
        np.testing.assert_allclose([area,rates['fpr'],rates['tpr']],[r.auc_selected,r.fpr,r.tpr],atol=1e-12)
        curves.append(c.assign(h=r.altitude_km,lf=r.lf_pct,fs=r.fs_height_m))
    save(6,pd.concat(curves))
    save('M_resumo',met)
if __name__=='__main__': generate()
