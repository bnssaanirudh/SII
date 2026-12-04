# GSL ARRAY-D-26-06340 | One-cell, self-contained standalone runner
# Modes: SELFTEST (no download), SMOKE (real UCI, 2 folds), PAPER (real UCI, all 56 folds).
# All data, models, predictions, and outputs remain generated at runtime; no simulated scores masquerade as UCI results.

import os
# ---------------------------- USER CONFIGURATION -----------------------------
RUN_MODE = os.environ.get("GSL_RUN_MODE", "PAPER").strip().upper()  # SELFTEST | SMOKE | PAPER
MOUNT_GOOGLE_DRIVE = True             # Auto-mount on Google Colab; local Python ignores this
WORK_DIR = ""                        # Empty: Google Drive when available, else ./GSL_Array_Standalone_Run
UCI_ZIP_PATH = ""                    # Optional path to official downloaded archive (Drive or /content)
UCI_EXTRACTED_DATA_DIR = ""          # Optional directory containing a05/p1/s01.txt etc.
RUN_POLICY_SPECIFIC_CALIBRATION = True  # Keep True for full publication comparison
SAVE_TEST_TRIALS = True
MAKE_FINAL_ZIP = True
# For PAPER the following are fixed to the original Notebook 09 protocol:
# 8 subjects, 56 folds, 2 deltas, 60 segments/class/subject,
# 400 calibration replays/class, 500 testing replays/class, scales 1.0..2.5 by 0.1,
# 100 max steps, 5 sensor levels and identical baseline cutoffs.
# -----------------------------------------------------------------------------

import sys, importlib.util, subprocess, math, json, hashlib, re, zipfile, time
import platform, shutil, tempfile, urllib.request, traceback, marshal
from pathlib import Path, PurePosixPath
from datetime import datetime, timezone
from collections import defaultdict

# Colab usually has these already; install only if unavailable.
required = [("numpy","numpy"), ("pandas","pandas"), ("sklearn","scikit-learn"), ("matplotlib","matplotlib")]
missing = [pip for module,pip in required if importlib.util.find_spec(module) is None]
if missing:
    subprocess.check_call([sys.executable,"-m","pip","install","-q",*missing])
import numpy as np
import pandas as pd
import sklearn
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

VERSION = "GSL-DIR-CERT-1.0.0-2026-11-15"
UCI_DOI = "10.24432/C5C59F"
UCI_URLS = [
    "https://archive.ics.uci.edu/static/public/256/daily%2Band%2Bsports%2Bactivities.zip",
    "https://archive.ics.uci.edu/static/public/256/daily+and+sports+activities.zip",
]
SUBJECTS = tuple(range(1,9))
CLASSES = (5,6)  # H0: ascending stairs (a05); H1: descending stairs (a06)
LEVELS = (1,2,3,4,5)
LEVEL_COLS = {k: np.arange(9*k) for k in LEVELS}
RHO = (0.20,0.40,0.60,0.80)
LEVEL_COST = np.array([1.,2.,3.,4.,5.])
METHODS = ("directional_gated", "symmetric_margin_ablation", "reversible_posterior",
           "fixed_schedule", "weak_only", "oracle_all")
DELTA_GRID = (0.05,0.01)
SEED = 20260921
SCALE_GRID = tuple(round(1.0+i*0.1,2) for i in range(16))
MAX_STEPS = 100

if RUN_MODE not in {"SELFTEST","SMOKE","PAPER"}:
    raise ValueError("RUN_MODE must be SELFTEST, SMOKE or PAPER")
if RUN_MODE == "PAPER":
    MAX_SEGMENTS, N_CAL, N_TEST, FOLD_LIMIT = 60, 400, 500, 56
    SCALES, DELTAS = SCALE_GRID, DELTA_GRID
elif RUN_MODE == "SMOKE":
    MAX_SEGMENTS, N_CAL, N_TEST, FOLD_LIMIT = 6, 8, 10, 2
    SCALES, DELTAS = (1.0,1.5,2.0), (0.05,0.01)
else:
    MAX_SEGMENTS, N_CAL, N_TEST, FOLD_LIMIT = 6, 8, 10, 0
    SCALES, DELTAS = (1.0,1.5), (0.05,)

if WORK_DIR:
    ROOT = Path(WORK_DIR).expanduser().resolve()
else:
    if MOUNT_GOOGLE_DRIVE and (('google.colab' in sys.modules) or ('google' in sys.modules and importlib.util.find_spec('google.colab') is not None) or (importlib.util.find_spec('google') is not None and importlib.util.find_spec('google.colab') is not None)):
        from google.colab import drive
        drive.mount('/content/drive', force_remount=False)
        ROOT = Path('/content/drive/MyDrive/GSL_Array_Standalone_Run')
    else:
        ROOT = (Path.cwd()/'GSL_Array_Standalone_Run').resolve()
DIR = ROOT / ("PAPER_UCI_REAL" if RUN_MODE=="PAPER" else "SMOKE_UCI_REAL" if RUN_MODE=="SMOKE" else "SELFTEST_SYNTHETIC")
DIR.mkdir(parents=True, exist_ok=True)
DATA = ROOT/'dataset'
CACHE = ROOT/'feature_cache'
DATA.mkdir(exist_ok=True, parents=True)
CACHE.mkdir(exist_ok=True, parents=True)
TASKS = DIR/'completed_tasks'; TASKS.mkdir(exist_ok=True, parents=True)
RESULTS = DIR/'results'; RESULTS.mkdir(exist_ok=True, parents=True)
FIGURES = DIR/'figures'; FIGURES.mkdir(exist_ok=True, parents=True)


def now():
    return datetime.now(timezone.utc).isoformat()
def sha256(path, chunk=1024*1024):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for block in iter(lambda:f.read(chunk),b''):
            h.update(block)
    return h.hexdigest()
def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':'),default=str).encode()).hexdigest()
def atomic_bytes(path, byts):
    path=Path(path); path.parent.mkdir(exist_ok=True, parents=True)
    tmp=path.with_name(path.name+'.'+str(os.getpid())+'.partial')
    try:
        with open(tmp,'wb') as f:
            f.write(byts); f.flush(); os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if tmp.exists(): tmp.unlink()
def atomic_text(path, obj):
    atomic_bytes(path, str(obj).encode('utf-8'))
def atomic_csv(path, frame):
    path=Path(path)
    tmp=path.with_name(path.stem+'.partial'+path.suffix)
    try:
        frame.to_csv(tmp,index=False,compression='gzip' if path.suffix=='.gz' else None)
        os.replace(tmp,path)
    finally:
        if tmp.exists(): tmp.unlink()
def log(*items):
    msg=' '.join(str(x) for x in items)
    print(msg,flush=True)
    with (DIR/'run_log.txt').open('a',encoding='utf8') as f: f.write(f'[{now()}] {msg}\n')

def wilson(k,n):
    if n<=0: return (float('nan'),float('nan'))
    z=1.959963984540054; p=float(k)/n; den=1+z*z/n
    ctr=(p+z*z/(2*n))/den
    half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
    return max(0.,ctr-half),min(1.,ctr+half)


def test_core_logic():
    # No dataset or internet needed: these only validate branch and vectorized consistency.
    s=np.array([-10.,-2.,1.,6.])
    d=np.maximum.accumulate(np.maximum(s,0.))
    assert list(d)==[0.,0.,1.,6.]
    assert abs(s[0])>1.0 and d[0]==0.0  # old bug: negative evidence unlocked
    scores={l:np.zeros((4,2),float) for l in LEVELS}
    for l in LEVELS:
        scores[l][:,0]=np.array([-5.,5.,-0.05,0.05])*l
        scores[l][:,1]=0.
    paths=np.tile(np.arange(4), (4,1))
    paths=np.concatenate([paths,paths],axis=1)
    y=np.array([6,5,6,5])
    a=simulate(scores,paths,y,0.05,'directional_gated',1.0,max_steps=8)
    b=simulate(scores,paths,y,0.05,'symmetric_margin_ablation',1.0,max_steps=8)
    assert np.all(a['n_sample_level_1'].to_numpy()>=1)
    assert a.loc[0,'ever_certified']==0 and b.loc[0,'ever_certified']==1
    # If the only certificate occurs on the terminal observation, no premium sensor was sampled.
    one=np.array([[0]],dtype=np.int32); one_y=np.array([5])
    pos={l:np.array([[5.,0.]]) for l in LEVELS}
    cert=simulate(pos,one,one_y,.05,'directional_gated',1.,max_steps=1).iloc[0]
    assert cert.ever_certified==1 and cert.ever_used_higher_sensor==0 and cert.total_cost==1.
    # A censored sample is NOT a threshold-terminated decision.
    zeros={l:np.zeros((1,2)) for l in LEVELS}
    cap=simulate(zeros,one,one_y,.05,'directional_gated',1.,max_steps=1).iloc[0]
    assert cap.capped==1 and cap.pred==-1 and np.isnan(cap.terminal_error) and cap.failure==1
    # A previous positive certificate cannot be retracted after negative evidence.
    flip={l:np.array([[1.5,0.],[-10.,0.]]) for l in LEVELS}
    flip_res=simulate(flip,np.array([[0,1]]),np.array([6]),.05,'directional_gated',2.,max_steps=2).iloc[0]
    assert flip_res.ever_certified==1 and flip_res.first_cert_level_2==1
    assert bool((a['total_cost']>=a['tau_observed']).all())
    for m in METHODS:
        c=simulate(scores,paths,y,0.05,m,1.0,max_steps=8)
        assert len(c)==4 and c['tau_observed'].between(1,8).all()
        assert bool((c['terminal_error'].isna()==c['capped'].astype(bool)).all())
        assert bool((c['failure']>=c['capped']).all())
    log('SELF-TEST PASSED: sign, censoring, all 6 policies, cost, termination consistency')


def get_zip():
    if UCI_ZIP_PATH:
        p=Path(UCI_ZIP_PATH).expanduser()
        if not p.is_file(): raise FileNotFoundError(f'Configured UCI_ZIP_PATH does not exist: {p}')
        if not zipfile.is_zipfile(p): raise ValueError(f'Not a valid ZIP file: {p}')
        return p
    p=DATA/'uci_daily_and_sports_activities_256.zip'
    if p.exists() and zipfile.is_zipfile(p): return p
    if p.exists(): p.unlink()
    for url in UCI_URLS:
        for attempt in range(1,3):
            tmp=p.with_suffix('.part')
            try:
                log('Downloading official UCI dataset',url,'attempt',attempt)
                req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 (research replication)'})
                with urllib.request.urlopen(req,timeout=120) as resp, open(tmp,'wb') as out:
                    shutil.copyfileobj(resp,out,1024*1024)
                if not zipfile.is_zipfile(tmp): raise ValueError('Downloaded content is not a ZIP archive')
                os.replace(tmp,p)
                log('UCI dataset downloaded:',p,'size MB',round(p.stat().st_size/1e6,1))
                return p
            except Exception as e:
                log('UCI download attempt failed:',str(e)[:250])
                if tmp.exists(): tmp.unlink()
                time.sleep(1)
    raise RuntimeError('Official UCI archive unavailable. Download it from '
                       'https://archive.ics.uci.edu/dataset/256/daily+and+sports+activities '
                       'and set UCI_ZIP_PATH at the top, or set UCI_EXTRACTED_DATA_DIR. '
                       'No substitute or simulated dataset will be used for real runs.')


def safe_extract_selected(zf,target,recursion=0):
    # The outer UCI ZIP sometimes contains an inner ZIP. Only retain a05 and a06 segment data.
    if recursion>3: raise RuntimeError('Excessive nested ZIP archive depth')
    target.mkdir(parents=True,exist_ok=True)
    extracted=0
    for info in zf.infolist():
        if info.is_dir(): continue
        parts=PurePosixPath(info.filename.replace('\\','/')).parts
        if not parts or '..' in parts or parts[0] in ('/','') or info.file_size>900*1024*1024:
            raise ValueError('Unsafe ZIP member encountered: '+info.filename)
        basename=parts[-1].lower()
        is_seg=(basename.endswith('.txt') and basename.startswith('s')
                and (('a05' in [p.lower() for p in parts]) or ('a06' in [p.lower() for p in parts])))
        if is_seg:
            dest=target.joinpath(*parts); dest.parent.mkdir(parents=True,exist_ok=True)
            if not dest.exists() or dest.stat().st_size != info.file_size:
                with zf.open(info) as inf, open(dest.with_suffix('.partial'),'wb') as out:
                    shutil.copyfileobj(inf,out,1024*1024)
                os.replace(dest.with_suffix('.partial'),dest)
            extracted+=1
        elif basename.endswith('.zip'):
            with tempfile.TemporaryDirectory() as td:
                nested=Path(td)/'inner.zip'
                with zf.open(info) as inf, open(nested,'wb') as out:
                    shutil.copyfileobj(inf,out,1024*1024)
                if zipfile.is_zipfile(nested):
                    with zipfile.ZipFile(nested) as nz:
                        extracted+=safe_extract_selected(nz,target,recursion+1)
    return extracted


def locate_data(directory):
    directory=Path(directory)
    if (directory/'a05'/'p1').is_dir() and (directory/'a06'/'p1').is_dir(): return directory
    for p in sorted(directory.rglob('a05')):
        if p.is_dir() and (p/'p1').is_dir() and (p.parent/'a06'/'p1').is_dir(): return p.parent
    raise FileNotFoundError(f'Could not locate a05/p1 and a06/p1 under {directory}')


def acquire_index():
    archive=None
    if UCI_EXTRACTED_DATA_DIR:
        root=locate_data(UCI_EXTRACTED_DATA_DIR)
    else:
        archive=get_zip()
        ext=DATA/'uci_selected_a05_a06'
        try:
            root=locate_data(ext)
            is_complete=all(len(list((root/f'a{cls:02d}'/f'p{subj}').glob('s*.txt')))>=MAX_SEGMENTS
                for cls in CLASSES for subj in SUBJECTS)
        except FileNotFoundError:
            is_complete=False
        if not is_complete:
            # Idempotent repair after interrupted extraction: restore any missing segments.
            with zipfile.ZipFile(archive) as zf:
                extracted=safe_extract_selected(zf,ext)
            log('Extracted/verified',extracted,'activity 05/06 segments')
            root=locate_data(ext)
    rows=[]
    for cls in CLASSES:
        for subj in SUBJECTS:
            files=sorted((root/f'a{cls:02d}'/f'p{subj}').glob('s*.txt'))
            files=files[:MAX_SEGMENTS]
            if len(files)<MAX_SEGMENTS:
                raise RuntimeError(f'Not enough authentic segments a{cls:02d}/p{subj}: '
                                   f'{len(files)} < {MAX_SEGMENTS}. Check the archive/source.')
            for fp in files:
                rows.append(dict(activity=cls,subject=subj,segment=int(fp.stem[1:]),path=str(fp)))
    index=pd.DataFrame(rows)
    if len(index)!=2*8*MAX_SEGMENTS: raise AssertionError('Incomplete index')
    if archive is not None:
        fingerprint={'source':'OFFICIAL_URL_OR_USER_PROVIDED_ZIP',
                     'origin_verification':'downloaded_official_url' if not UCI_ZIP_PATH else 'user_supplied_zip_not_authenticated',
                     'sha256':sha256(archive),'bytes':archive.stat().st_size}
    else:
        digest_stream=hashlib.sha256()
        for fp in index.path:
            digest_stream.update(sha256(fp).encode())
        fingerprint={'source':'user_extracted_uci_segments',
                     'origin_verification':'user_supplied_directory_not_authenticated',
                     'selected_raw_segments_sha256':digest_stream.hexdigest()}
    # Fingerprint always includes chosen activity/subject/segment IDs, preventing stale reuse.
    fingerprint['index_sha256']=digest(index[['activity','subject','segment']].to_dict('records'))
    fingerprint['dataset_doi']=UCI_DOI
    log('Verified UCI-format hierarchy (source origin:',fingerprint['origin_verification']+'):',root,'indexed segments',len(index))
    return index, fingerprint


def summarize_raw(x):
    return np.concatenate([x.mean(0),x.std(0,ddof=1),x.min(0),x.max(0),
        np.sqrt(np.mean(x*x,axis=0)),np.quantile(x,0.10,axis=0),np.quantile(x,0.90,axis=0)])


def make_features(index,fingerprint):
    key=digest({'data':fingerprint,'max_segments':MAX_SEGMENTS,'level_cols':'cumulative_9_by_unit',
                'features':'mean,std_ddof1,min,max,rms,q10,q90','cache_version':2})[:20]
    path=CACHE/f'uci_features_{key}.npz'
    if path.exists():
        try:
            with np.load(path,allow_pickle=False) as z:
                features={l:z[f'L{l}'].copy() for l in LEVELS}
            assert all(v.shape==(len(index),63*l) and np.isfinite(v).all() for l,v in features.items())
            log('Reused features cache:',path.name)
            return features
        except Exception as e:
            log('Cache damaged/incompatible, rebuilding:',str(e)[:100]); path.unlink()
    arrs={l:[] for l in LEVELS}
    for i,fp in enumerate(index.path,1):
        x=np.loadtxt(fp,delimiter=',')
        if x.shape!=(125,45) or not np.isfinite(x).all():
            raise ValueError(f'Raw UCI file malformed: {fp}, shape={x.shape}')
        for l in LEVELS: arrs[l].append(summarize_raw(x[:,LEVEL_COLS[l]]))
        if i%160==0: log('Feature extraction',i,'/',len(index))
    feats={l:np.vstack(v).astype('float64') for l,v in arrs.items()}
    with tempfile.NamedTemporaryFile(suffix='.npz',dir=str(CACHE),delete=False) as f: tmp=Path(f.name)
    try:
        np.savez_compressed(tmp,**{f'L{l}':feats[l] for l in LEVELS})
        os.replace(tmp,path)
    finally:
        if tmp.exists():tmp.unlink()
    log('Saved feature cache',path.name)
    return feats


class GaussianLevelModel:
    def __init__(self, n_components=12,var_floor=1e-3):
        self.n_components=n_components; self.var_floor=var_floor
    def fit(self,X,y):
        self.classes_=np.sort(np.unique(y))
        if list(self.classes_)!=list(CLASSES):
            raise RuntimeError('H0/H1 score-order mismatch; expected classes [5,6]')
        self.scaler_=StandardScaler().fit(X)
        Z0=self.scaler_.transform(X)
        ncomp=min(self.n_components,Z0.shape[1],max(2,len(Z0)-len(self.classes_)-1))
        self.pca_=PCA(n_components=ncomp,random_state=SEED).fit(Z0)
        Z=self.pca_.transform(Z0)
        self.mu_=np.vstack([Z[y==c].mean(0) for c in self.classes_])
        self.var_=np.vstack([np.maximum(Z[y==c].var(0,ddof=1),self.var_floor) for c in self.classes_])
        return self
    def loglik(self,X):
        Z=self.pca_.transform(self.scaler_.transform(X))
        out=np.empty((len(Z),2),float)
        for j in range(2):
            out[:,j]=-0.5*np.sum(np.log(2*np.pi*self.var_[j])+(Z-self.mu_[j])**2/self.var_[j],axis=1)
        return out


def score_fold(index,features,train_subjects):
    train=(index.subject.isin(train_subjects)).to_numpy()
    y=index.activity.to_numpy()
    if set(y[train])!=set(CLASSES): raise RuntimeError('Missing class in training fold')
    scores={}
    for l in LEVELS:
        model=GaussianLevelModel().fit(features[l][train],y[train])
        scores[l]=model.loglik(features[l])
        assert scores[l].shape==(len(index),2) and np.isfinite(scores[l]).all()
    return scores


def folds_for_mode():
    rows=[]
    for test in SUBJECTS:
        for cal in SUBJECTS:
            if test==cal: continue
            train=[int(s) for s in SUBJECTS if s not in (test,cal)]
            rows.append(dict(fold_id=len(rows),test_subject=int(test),cal_subject=int(cal),train_subjects=train))
    assert len(rows)==56 and all(len(f['train_subjects'])==6 for f in rows)
    return rows[:FOLD_LIMIT]


def replay_seed(fold_id,delta,cls,rep,phase):
    offset={'cal':10_000_000,'test':20_000_000}[phase]
    return SEED+offset+100_000*int(fold_id)+int(delta*1_000_000)+100*int(cls)+int(rep)


def make_streams(index,subject,fold_id,delta,phase,n_reps):
    blocks=[]; ys=[]; reps=[]
    for cls in CLASSES:
        candidates=np.flatnonzero((index.subject==subject)&(index.activity==cls))
        if len(candidates)<2:raise RuntimeError('Not enough replay candidates')
        for rep in range(n_reps):
            rng=np.random.default_rng(replay_seed(fold_id,delta,cls,rep,phase))
            arr=np.empty(MAX_STEPS,np.int32); ptr=0
            while ptr<MAX_STEPS:
                perm=rng.permutation(candidates)
                take=min(len(perm),MAX_STEPS-ptr)
                arr[ptr:ptr+take]=perm[:take]
                ptr+=take
            blocks.append(arr); ys.append(cls); reps.append(rep)
    return np.vstack(blocks),np.asarray(ys,int),np.asarray(reps,int)


def simulate(score_cache,paths,truth,delta,method,scale,max_steps=MAX_STEPS):
    if method not in METHODS: raise ValueError(method)
    n=len(truth)
    if paths.shape[0]!=n or paths.shape[1]<max_steps: raise ValueError('Bad replay path shape')
    A=float(scale)*math.log(1/float(delta))
    thresholds=np.asarray(RHO)*A
    cum=np.zeros((n,2),float)
    running_pos=np.zeros(n,float)
    max_level=np.ones(n,np.int8)
    previous_level=np.ones(n,np.int8)
    active=np.ones(n,bool)
    stopped=np.zeros(n,bool)
    pred=np.full(n,-1,int)
    tau=np.zeros(n,int)
    cost=np.zeros(n,float)
    stage_counts=np.zeros((n,5),np.int16)
    first_cert=np.full((n,4),-1,np.int16)
    cert_level=np.ones(n,np.int8)
    relocks=np.zeros(n,int)
    for t in range(1,max_steps+1):
        rr=np.flatnonzero(active)
        if not len(rr):break
        if method=='oracle_all': level=np.full(len(rr),5,int)
        elif method=='weak_only': level=np.ones(len(rr),int)
        elif method=='fixed_schedule': level=np.full(len(rr),min(5,1+(t-1)//6),int)
        elif method=='reversible_posterior':
            if t==1: level=np.ones(len(rr),int)
            else:
                margin=np.abs(cum[rr,0]-cum[rr,1])
                conf=1/(1+np.exp(-np.minimum(margin,700)))
                cuts=np.array([0.65,0.75,0.85,0.93])
                level=1+np.sum(conf[:,None]>=cuts[None,:],axis=1)
                relocks[rr]+=(level<previous_level[rr]).astype(int)
        else:
            level=max_level[rr].astype(int)
        previous_level[rr]=level
        idx=paths[rr,t-1]
        for lv in LEVELS:
            at=(level==lv)
            if np.any(at):
                ar=rr[at]
                cum[ar]+=score_cache[lv][idx[at]]
                stage_counts[ar,lv-1]+=1
                cost[ar]+=LEVEL_COST[lv-1]
        diff=cum[rr,0]-cum[rr,1]
        if method in ('directional_gated','symmetric_margin_ablation'):
            if method=='directional_gated':
                running_pos[rr]=np.maximum(running_pos[rr],diff)
                ev=running_pos[rr]
            else:
                ev=np.abs(diff)
            new_level=(1+np.sum(ev[:,None]>=thresholds[None,:],axis=1)).astype(np.int8)
            new_level=np.maximum(max_level[rr],new_level)
            old=max_level[rr].copy()
            for boundary in range(1,5):
                freshly=(old<=boundary)&(new_level>boundary)
                first_cert[rr[freshly],boundary-1]=t
            max_level[rr]=new_level
            cert_level[rr]=new_level
        terminal=(np.abs(diff)>=A)
        if np.any(terminal):
            q=rr[terminal]
            pred[q]=np.where(diff[terminal]>=0,CLASSES[0],CLASSES[1])
            tau[q]=t
            stopped[q]=True
            active[q]=False
    tau[active]=max_steps
    capped=~stopped
    forced=np.where(cum[:,0]-cum[:,1]>=0,CLASSES[0],CLASSES[1])
    failure=np.where(capped,1,(pred!=truth).astype(int))
    error=np.where(capped,np.nan,(pred!=truth).astype(float))
    certified=(cert_level>1)
    used_higher=(stage_counts[:,1:].sum(axis=1)>0)
    gate=(method in ('directional_gated','symmetric_margin_ablation'))
    data={
        'true':truth.astype(int), 'pred':pred,'forced_argmax_pred':forced,
        'terminal_error':error,'failure':failure,'capped':capped.astype(int),
        'forced_argmax_error':(forced!=truth).astype(int),
        'tau_observed':tau,'total_cost':cost,
        'last_sampled_level':np.max(np.where(stage_counts>0,np.arange(1,6),0),axis=1),
        'final_certified_level':cert_level if gate else np.full(n,-1,int),
        'ever_certified':certified.astype(int) if gate else np.full(n,-1,int),
        'ever_used_higher_sensor':used_higher.astype(int),
        'false_certification':(certified & (truth==CLASSES[1])).astype(int) if gate else np.full(n,-1,int),
        'relocks':relocks,
    }
    for l in LEVELS:
        data[f'n_sample_level_{l}']=stage_counts[:,l-1]
    for k in range(4):
        data[f'first_cert_level_{k+2}']=first_cert[:,k]
        data[f'issued_cert_level_{k+2}']=(first_cert[:,k]>=0).astype(int) if gate else np.full(n,-1,int)
    return pd.DataFrame(data)


def metrics(df):
    n=len(df); k=int(df.failure.sum())
    lo,hi=wilson(k,n)
    class_his=[]; class_summary=[]
    for c in CLASSES:
        part=df[df.true==c]
        kc=int(part.failure.sum()); lc,hc=wilson(kc,len(part))
        class_his.append(hc)
        class_summary.append(dict(cls=c,n=len(part),failures=kc,failure_rate=kc/len(part),wilson_lo=lc,wilson_hi=hc,
            cap_rate=float(part.capped.mean()),terminal_errors=int(part.terminal_error.sum())))
    stopped=df[df.capped==0]
    return dict(n=n,failures=k,failure_rate=k/n,failure_ci_lo=lo,failure_ci_hi=hi,
        terminal_error_among_completed=(float(stopped.terminal_error.mean()) if len(stopped) else None),
        n_completed=len(stopped),cap_rate=float(df.capped.mean()),
        forced_argmax_error_rate_DIAGNOSTIC=float(df.forced_argmax_error.mean()),
        mean_tau_observed=float(df.tau_observed.mean()),
        mean_total_cost=float(df.total_cost.mean()),
        mean_sensor_cost=float(df.total_cost.mean()), # original field naming, cumulative cost
        mean_samples_higher=float(df.ever_used_higher_sensor.mean()),
        true_unlock_H0=float(df[df.true==CLASSES[0]].issued_cert_level_2.mean()) if (df.ever_certified>=0).all() else None,
        false_unlock_H1=float(df[df.true==CLASSES[1]].issued_cert_level_2.mean()) if (df.ever_certified>=0).all() else None,
        classwise_max_upper=float(max(class_his)),class_details_json=json.dumps(class_summary))


def choose_scale(scores,streams,truth,delta,method):
    rows=[]; chosen=None
    for scale in SCALES:
        df=simulate(scores,streams,truth,delta,method,scale)
        m=metrics(df)
        pass_pooled=m['failure_ci_hi']<=delta
        pass_class=m['classwise_max_upper']<=delta
        rows.append(dict(method=method,threshold_scale=scale,pooled_pass=pass_pooled,
            classwise_pass=pass_class,**m))
        if pass_pooled:
            chosen=scale; break
    if chosen is None: chosen=SCALES[-1]
    return dict(scale=float(chosen),pooled_pass=bool(any(r['pooled_pass'] for r in rows)),
                classwise_pass=bool(rows[-1]['classwise_pass']) if any(r['pooled_pass'] for r in rows) else False,
                path=pd.DataFrame(rows))


def run_task(index,scores,fold,delta,run_signature):
    ident=f"fold_{fold['fold_id']:02d}_delta_{str(delta).replace('.','p')}"
    task=TASKS/ident; task.mkdir(parents=True,exist_ok=True)
    done=task/'DONE.json'
    if done.exists():
        try:
            marker=json.loads(done.read_text())
            if marker.get('run_signature')==run_signature and all((task/name).exists() and sha256(task/name)==h
                for name,h in marker['sha256'].items()):
                log('RESUME verified:',ident)
                return
        except Exception as e: log('Invalid checkpoint, recalculating:',ident,str(e)[:150])
    fold_id=fold['fold_id']
    cal_paths,cal_y,cal_reps=make_streams(index,fold['cal_subject'],fold_id,delta,'cal',N_CAL)
    test_paths,test_y,test_reps=make_streams(index,fold['test_subject'],fold_id,delta,'test',N_TEST)
    selected_common=choose_scale(scores,cal_paths,cal_y,delta,'directional_gated')
    scale_common=selected_common['scale']
    calibration_rows=[]
    cp=selected_common['path'].copy(); cp['analysis']='common';calibration_rows.append(cp)
    results=[]; summary=[]; classwise_rows=[]
    choices={'directional_gated':selected_common}
    for method in METHODS:
        if RUN_POLICY_SPECIFIC_CALIBRATION and method!='directional_gated':
            choices[method]=choose_scale(scores,cal_paths,cal_y,delta,method)
        if RUN_POLICY_SPECIFIC_CALIBRATION:
            pp=choices[method]['path'].copy();pp['analysis']='policy_specific';calibration_rows.append(pp)
        for analysis in (('common',) if not RUN_POLICY_SPECIFIC_CALIBRATION else ('common','policy_specific')):
            choice=selected_common if analysis=='common' else choices[method]
            df=simulate(scores,test_paths,test_y,delta,method,choice['scale'])
            df['rep']=test_reps
            df['analysis']=analysis;df['method']=method;df['delta']=delta;df['scale']=choice['scale']
            df['fold_id']=fold_id;df['test_subject']=fold['test_subject'];df['cal_subject']=fold['cal_subject']
            m=metrics(df)
            summary.append(dict(analysis=analysis,method=method,delta=delta,fold_id=fold_id,
                test_subject=fold['test_subject'],cal_subject=fold['cal_subject'],
                selected_scale=choice['scale'],calibration_pooled_pass=choice['pooled_pass'],
                calibration_classwise_pass=choice['classwise_pass'],**m))
            # Classwise rates and every certification boundary, including H1 false unlock.
            for cls,sub in df.groupby('true'):
                cr=dict(analysis=analysis,method=method,delta=delta,fold_id=fold_id,
                    test_subject=fold['test_subject'],cal_subject=fold['cal_subject'],true_class=int(cls),
                    n=len(sub),failures=int(sub.failure.sum()),failure_rate=float(sub.failure.mean()),
                    terminal_errors_among_completed=int(sub.terminal_error.sum()),
                    n_completed=int((sub.capped==0).sum()),cap_rate=float(sub.capped.mean()),
                    mean_cost=float(sub.total_cost.mean()),mean_tau=float(sub.tau_observed.mean()),
                    higher_sensor_used_rate=float(sub.ever_used_higher_sensor.mean()))
                for k in range(2,6):
                    cr[f'issued_cert_level_{k}_rate']=(float(sub[f'issued_cert_level_{k}'].mean())
                        if method in ('directional_gated','symmetric_margin_ablation') else np.nan)
                classwise_rows.append(cr)
            if SAVE_TEST_TRIALS:results.append(df)
    cps=pd.concat(calibration_rows,ignore_index=True)
    cps['fold_id']=fold_id;cps['test_subject']=fold['test_subject'];cps['cal_subject']=fold['cal_subject'];cps['delta']=delta
    files={
        'fold_summary.csv':pd.DataFrame(summary),
        'test_classwise_summary.csv':pd.DataFrame(classwise_rows),
        'calibration_paths.csv.gz':cps,
    }
    if SAVE_TEST_TRIALS: files['test_trials.csv.gz']=pd.concat(results,ignore_index=True)
    for name,frame in files.items(): atomic_csv(task/name,frame)
    mapping={name:sha256(task/name) for name in files}
    done_meta={'run_signature':run_signature,'dataset_source':'UCI_REAL','created_utc':now(),
               'fold_id':fold_id,'delta':delta,'sha256':mapping,
               'n_summary_rows':len(summary),'n_test_trials_per_class':N_TEST}
    atomic_text(done,json.dumps(done_meta,indent=2,allow_nan=False))
    log('SAVED',ident,'gate common scale',scale_common,
        'calibration pass',selected_common['pooled_pass'],'rows',len(summary))


def bootstrap_mean(values,seed=17,n_boot=10000):
    v=np.asarray(values,dtype=float)
    if not len(v) or not np.isfinite(v).all():return (float('nan'),float('nan'))
    rg=np.random.default_rng(seed)
    means=v[rg.integers(0,len(v),size=(n_boot,len(v)))].mean(axis=1)
    return (float(np.quantile(means,.025)),float(np.quantile(means,.975)))


def final_aggregation(folds,run_signature):
    expected=len(folds)*len(DELTAS)
    paths=sorted(TASKS.glob('fold_*/DONE.json'))
    checked=[]
    for marker_path in paths:
        mark=json.loads(marker_path.read_text()); parent=marker_path.parent
        if mark.get('run_signature')!=run_signature: continue
        if not all((parent/name).exists() and sha256(parent/name)==h for name,h in mark['sha256'].items()):
            raise RuntimeError('Corrupt task marker: '+str(marker_path))
        checked.append(parent)
    if len(checked)!=expected:
        raise RuntimeError(f'Incomplete task set: {len(checked)} / {expected}, cannot aggregate')
    summ=pd.concat([pd.read_csv(d/'fold_summary.csv') for d in checked],ignore_index=True)
    calibr=pd.concat([pd.read_csv(d/'calibration_paths.csv.gz') for d in checked],ignore_index=True)
    classwise=pd.concat([pd.read_csv(d/'test_classwise_summary.csv') for d in checked],ignore_index=True)
    # Strict row integrity, fold/cal/test subject disjointness, no zero denominators.
    kinds=2 if RUN_POLICY_SPECIFIC_CALIBRATION else 1
    if len(summ)!=expected*len(METHODS)*kinds: raise RuntimeError('Wrong summary row count')
    if not (summ.n==(2*N_TEST)).all(): raise RuntimeError('Incorrect test trial count')
    if len(classwise)!=2*len(summ) or not (classwise.n==N_TEST).all():
        raise RuntimeError('Incorrect per-class rows / sample counts')
    if not set(summ.method)==set(METHODS): raise RuntimeError('Missing comparator')
    if not set(np.round(summ.delta,4))==set(DELTAS): raise RuntimeError('Missing delta')
    if not (summ.test_subject!=summ.cal_subject).all(): raise RuntimeError('Leakage: test/cal overlap')
    if not summ.cap_rate.between(0,1).all(): raise RuntimeError('Invalid censoring rate')
    if (summ.mean_total_cost < summ.mean_tau_observed-1e-9).any():
        raise RuntimeError('Sensor costs smaller than observation counts')
    atomic_csv(RESULTS/'fold_summary.csv',summ)
    atomic_csv(RESULTS/'calibration_paths.csv.gz',calibr)
    atomic_csv(RESULTS/'fold_classwise_summary.csv',classwise)
    cert_cols=[f'issued_cert_level_{k}_rate' for k in range(2,6)]
    metric_cols=['failure_rate','cap_rate','mean_cost','mean_tau','higher_sensor_used_rate']+cert_cols
    subject_class=(classwise.groupby(['analysis','delta','method','test_subject','true_class'],as_index=False)
                   [metric_cols].mean())
    macro_class=(subject_class.groupby(['analysis','delta','method','true_class'],as_index=False)
                 [metric_cols].mean())
    atomic_csv(RESULTS/'subject_classwise_summary.csv',subject_class)
    atomic_csv(RESULTS/'macro_classwise_summary.csv',macro_class)
    subject=(summ.groupby(['analysis','delta','method','test_subject'],as_index=False)
             .agg(failure_rate=('failure_rate','mean'),mean_total_cost=('mean_total_cost','mean'),
                cap_rate=('cap_rate','mean'),false_unlock_H1=('false_unlock_H1','mean'),
                true_unlock_H0=('true_unlock_H0','mean'),
                calibration_pass_rate=('calibration_pooled_pass','mean'),
                n_cal_folds=('fold_id','nunique')))
    atomic_csv(RESULTS/'subject_summary.csv',subject)
    macro=[]; paired=[]
    for (analysis,delta,method),g in subject.groupby(['analysis','delta','method'],sort=True):
        if RUN_MODE=='PAPER' and (len(g)!=8 or (g.n_cal_folds!=7).any()):
            raise RuntimeError('Subject-level independence structure invalid')
        cost=np.asarray(g.mean_total_cost,float);err=np.asarray(g.failure_rate,float)
        c_lo,c_hi=bootstrap_mean(cost,seed=SEED+int(delta*1000)+23)
        e_lo,e_hi=bootstrap_mean(err,seed=SEED+int(delta*1000)+47)
        fs=summ[(summ.analysis==analysis)&(summ.delta==delta)&(summ.method==method)]
        macro.append(dict(analysis=analysis,delta=delta,method=method,
            n_subjects=len(g),n_folds=len(fs),
            macro_failure=float(err.mean()),failure_ci_subject_lo=e_lo,failure_ci_subject_hi=e_hi,
            macro_cost=float(cost.mean()),cost_ci_subject_lo=c_lo,cost_ci_subject_hi=c_hi,
            macro_cap_rate=float(g.cap_rate.mean()),
            macro_calibration_pass_rate=float(g.calibration_pass_rate.mean()),
            macro_true_unlock_H0=float(g.true_unlock_H0.mean()) if method.endswith('gated') or method=='symmetric_margin_ablation' else np.nan,
            macro_false_unlock_H1=float(g.false_unlock_H1.mean()) if method.endswith('gated') or method=='symmetric_margin_ablation' else np.nan))
    for (analysis,delta),g in subject.groupby(['analysis','delta'],sort=True):
        pivot=g.pivot(index='test_subject',columns='method',values=['failure_rate','mean_total_cost'])
        for m in METHODS:
            if m=='directional_gated':continue
            cd=(pivot['mean_total_cost']['directional_gated']-pivot['mean_total_cost'][m]).to_numpy()
            ed=(pivot['failure_rate']['directional_gated']-pivot['failure_rate'][m]).to_numpy()
            ci=bootstrap_mean(cd,seed=SEED+int(delta*1000)+7)
            ei=bootstrap_mean(ed,seed=SEED+int(delta*1000)+8)
            paired.append(dict(analysis=analysis,delta=delta,comparator=m,n_subjects=len(cd),
                directional_minus_comparator_cost=float(cd.mean()),cost_diff_ci_lo=ci[0],cost_diff_ci_hi=ci[1],
                directional_minus_comparator_failure=float(ed.mean()),failure_diff_ci_lo=ei[0],failure_diff_ci_hi=ei[1]))
    macro=pd.DataFrame(macro);pair=pd.DataFrame(paired)
    atomic_csv(RESULTS/'macro_subject_level.csv',macro)
    atomic_csv(RESULTS/'paired_subject_differences.csv',pair)
    for analysis in sorted(subject.analysis.unique()):
        for delta in DELTAS:
            ss=subject[(subject.analysis==analysis)&(np.isclose(subject.delta,delta))]
            fig,ax=plt.subplots(figsize=(7,5))
            for meth in METHODS:
                v=ss[ss.method==meth]
                if len(v): ax.scatter(v.mean_total_cost.mean(),v.failure_rate.mean(),label=meth,s=55)
            ax.axhline(delta,ls='--',lw=1,label='Nominal delta (not a proven test guarantee)')
            ax.set_xlabel('Mean cumulative sensing cost (8-subject macro)')
            ax.set_ylabel('Conservative failure rate (errors + censored trials)')
            ax.set_title(f'UCI A5 vs A6 | {analysis} | delta={delta:g}')
            ax.legend(fontsize=7,loc='best');ax.grid(alpha=.15)
            fig.tight_layout()
            fig.savefig(FIGURES/f'cost_failure_{analysis}_delta_{str(delta).replace(".","p")}.pdf')
            plt.close(fig)
    # Explicit non-acceptance QC; separate execution integrity from scientific calibration.
    paper_profile=all((len(folds)==56, MAX_SEGMENTS==60, N_CAL==400,N_TEST==500,
            tuple(DELTAS)==DELTA_GRID,tuple(SCALES)==SCALE_GRID,MAX_STEPS==100,
            RUN_POLICY_SPECIFIC_CALIBRATION,SAVE_TEST_TRIALS))
    qc={
        'data_source':'UCI_FORMAT_DATA_VALIDATED;ORIGIN_REQUIRES_SOURCE_PROVENANCE',
        'run_mode':RUN_MODE,'version':VERSION,'config_signature':run_signature,
        'complete_tasks':len(checked),'expected_tasks':expected,
        'subject_independent_units':subject.test_subject.nunique(),
        '56_fold_publication_protocol':paper_profile and RUN_MODE=='PAPER',
        'uncensored_claims_prohibited':True,
        'guarantee_transfer_to_fitted_models_prohibited':True,
        'no_claim_of_publication_readiness':True,
        'any_calibration_failed':bool((~summ.calibration_pooled_pass.astype(bool)).any()),
        'any_censoring':bool((summ.cap_rate>0).any()),
    }
    atomic_text(RESULTS/'EXECUTION_QC.json',json.dumps(qc,indent=2,allow_nan=False))
    report=['UNVERIFIED MANUSCRIPT NUMERICAL SUMMARY — AUTHOR REVIEW REQUIRED',
        'The results are fitted-model cross-subject replays; they DO NOT inherit exact-model LR guarantees.',
        'Calibration criteria are empirical screening, not distribution-free guarantees.',
        '56 overlapping rotations correspond to 8 distinct held-out subjects, not 56 independent individuals.',
        'Failure rates count stopping caps as failures. Original Notebook 09 instead forced a class at the cap.',
        'The directional and symmetric methods are distinct. Do not mix them in one named result.',
        '',macro.to_string(index=False), '', 'Paired subject differences:',pair.to_string(index=False)]
    atomic_text(RESULTS/'MANUSCRIPT_NUMBERS_DRAFT_REQUIRES_REVIEW.txt','\n'.join(report))
    return qc,macro


def build_manifest_and_zip():
    manifest=[]
    for fp in sorted(DIR.rglob('*')):
        if fp.is_file() and fp.name not in ('SHA256_MANIFEST.csv','FULL_OUTPUT_PACKAGE.zip'):
            manifest.append(dict(path=fp.relative_to(DIR).as_posix(),bytes=fp.stat().st_size,sha256=sha256(fp)))
    atomic_csv(DIR/'SHA256_MANIFEST.csv',pd.DataFrame(manifest))
    if MAKE_FINAL_ZIP:
        target=DIR/'FULL_OUTPUT_PACKAGE.zip'
        tmp=DIR/'FULL_OUTPUT_PACKAGE.partial.zip'
        with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6,allowZip64=True) as z:
            for item in manifest:
                p=DIR/item['path']
                z.write(p,arcname=item['path'])
            z.write(DIR/'SHA256_MANIFEST.csv',arcname='SHA256_MANIFEST.csv')
        os.replace(tmp,target)
        with zipfile.ZipFile(target) as z:
            bad=z.testzip()
            if bad:raise RuntimeError('ZIP CRC failed for '+bad)
        log('Verified result ZIP:',target,'MB',round(target.stat().st_size/1e6,2))


def main():
    log('REVISION EXPERIMENT',VERSION,'mode',RUN_MODE,'UTC',now())
    test_core_logic()
    if RUN_MODE=='SELFTEST':
        atomic_text(DIR/'SELFTEST_NOT_PAPER_RESULTS.txt',
            'Only synthetic in-memory implementation assertions were executed. No UCI data or publication experiments.\n')
        log('SELFTEST complete. Change RUN_MODE="SMOKE" or "PAPER" to run real UCI experiments.')
        return
    index,fingerprint=acquire_index()
    features=make_features(index,fingerprint)
    folds=folds_for_mode()
    algorithm_digest=hashlib.sha256(b''.join(marshal.dumps(f.__code__) for f in (
        test_core_logic,make_features,GaussianLevelModel.fit,GaussianLevelModel.loglik,
        score_fold,replay_seed,make_streams,simulate,metrics,choose_scale,run_task,
        final_aggregation))).hexdigest()
    config=dict(version=VERSION,algorithm_digest=algorithm_digest,dataset_fingerprint=fingerprint,run_mode=RUN_MODE,
        folds=folds,max_segments=MAX_SEGMENTS,n_cal=N_CAL,n_test=N_TEST,
        deltas=DELTAS,scales=SCALES,max_steps=MAX_STEPS,seed=SEED,
        methods=METHODS,rho=RHO,level_cost=LEVEL_COST.tolist(),
        reversible_posterior_cuts=(0.65,0.75,0.85,0.93),
        Gaussian_components=12,Gaussian_var_floor=1e-3,
        policy_specific=RUN_POLICY_SPECIFIC_CALIBRATION,
        save_trials=SAVE_TEST_TRIALS,
        calibration_rule='pooled_95pct_Wilson_upper_on_terminal_errors_plus_censoring',
        known_model_guarantee_transfers=False)
    signature=digest(config)
    atomic_text(DIR/'RUN_CONFIG.json',json.dumps(config,indent=2,allow_nan=False))
    environment={'utc':now(),'python':platform.python_version(),
        'numpy':np.__version__,'pandas':pd.__version__,'sklearn':sklearn.__version__,
        'matplotlib':matplotlib.__version__,'platform':platform.platform()}
    atomic_text(DIR/'ENVIRONMENT.json',json.dumps(environment,indent=2))
    for i,fold in enumerate(folds,1):
        train=fold['train_subjects'];test=fold['test_subject'];cal=fold['cal_subject']
        assert len(train)==6 and not(set(train)&{test,cal}) and test!=cal
        log('FOLD',i,'/',len(folds),'train',train,'cal',cal,'test',test)
        scores=score_fold(index,features,train)
        for delta in DELTAS:
            run_task(index,scores,fold,delta,signature)
    qc,macro=final_aggregation(folds,signature)
    build_manifest_and_zip()
    log('COMPLETED',RUN_MODE,'UCI-format source benchmark;',len(folds),'folds;',
        len(DELTA_GRID if RUN_MODE=='PAPER' else DELTAS),'delta settings')
    log('RESULTS DIR:',RESULTS)
    log('NOTE: QC verifies execution integrity, NOT theoretical validity or journal readiness.')
    print('\n',macro.to_string(index=False))
    if RUN_MODE=='SMOKE':
        log('SMOKE runs are debug-only and must not be cited as paper-level evidence.')

try:
    main()
except Exception:
    log('RUN FAILED; successful individual fold/delta tasks remain checkpointed for resume')
    log(traceback.format_exc())
    raise
