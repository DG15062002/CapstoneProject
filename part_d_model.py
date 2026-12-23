"""Part D: leakage checks, model comparison, imbalance, threshold economics and OOF scores."""
import json
import os
import time
import numpy as np
import pandas as pd
from sklearn.compose import make_column_selector
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.linear_model import LogisticRegression
from sklearn.neighbors import KNeighborsClassifier
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from sklearn.model_selection import train_test_split, StratifiedKFold, cross_validate, cross_val_predict
from sklearn.metrics import (accuracy_score, precision_score, recall_score, f1_score,
                             roc_auc_score, confusion_matrix)
from imblearn.over_sampling import SMOTE

SEED=42
os.makedirs('outputs',exist_ok=True)
df=pd.read_csv('outputs/subscriber_features.csv')
# Empty count columns mean no tickets. Apply before selecting or splitting.
for col in ['tickets_90d','high_priority_tickets']:
    df[col]=df[col].fillna(0)
NUMERIC=['tenure_months','monthly_charges_inr','support_calls_30d','autopay','tickets_90d',
         'avg_resolution_hours','high_priority_tickets','usage_change_pct','usage_3m_avg_gb']
CATEGORICAL=['line','contract']
CANDIDATES=NUMERIC+CATEGORICAL
X=pd.get_dummies(df[CANDIDATES],columns=CATEGORICAL,drop_first=True).astype(float)
y=df['churned'].astype(int)
X_train,X_test,y_train,y_test=train_test_split(X,y,test_size=.2,random_state=SEED,stratify=y)
cv=StratifiedKFold(n_splits=5,shuffle=True,random_state=SEED)

def pipeline(model):
    return make_pipeline(SimpleImputer(strategy='median'),StandardScaler(),model)

def json_write(path,obj):
    with open(path,'w',encoding='utf-8') as f: json.dump(obj,f,indent=2)

# Split and lazy always-negative baseline.
smote_probe=SMOTE(random_state=SEED)
X_sm,y_sm=smote_probe.fit_resample(
    StandardScaler().fit_transform(SimpleImputer(strategy='median').fit_transform(X_train)),y_train)
json_write('outputs/split_and_baseline.json',{
 'train_rows':int(len(y_train)),'test_rows':int(len(y_test)),
 'train_churners':int(y_train.sum()),'test_churners':int(y_test.sum()),
 'lazy_accuracy':float(accuracy_score(y_test,np.zeros(len(y_test),dtype=int))),
 'lazy_recall':0,'smote_train_rows':int(len(y_sm)),'smote_train_churners':int(y_sm.sum())})

# Direction-free one-feature AUC scan. Text cancellation reason becomes a non-empty indicator.
leak_cols=pd.DataFrame(index=df.index)
for c in NUMERIC:
    leak_cols[c]=df[c].fillna(df[c].median())
leak_cols['retention_offer_declined']=pd.to_numeric(df['retention_offer_declined'],errors='coerce').fillna(0)
leak_cols['cancellation_reason']=df['cancellation_reason'].fillna('').astype(str).str.strip().ne('').astype(int)
scan=[]
for c in list(NUMERIC)+['retention_offer_declined','cancellation_reason']:
    a=roc_auc_score(y,leak_cols[c]); auc=max(a,1-a)
    scan.append([c,auc,bool(auc>=.90)])
pd.DataFrame(scan,columns=['feature','single_feature_auc','flagged']).to_csv('outputs/leakage_scan.csv',index=False)

# Compare plain logistic with the same split and a deliberately leaked feature set.
leak_X=pd.concat([X,leak_cols[['retention_offer_declined','cancellation_reason']].astype(float)],axis=1)
leak_results=[]
for variant,mat in [('clean',X),('with_leaks',leak_X)]:
    a=pipeline(LogisticRegression(max_iter=1000,random_state=SEED))
    a.fit(mat.iloc[X_train.index],y_train)
    probs=a.predict_proba(mat.iloc[X_test.index])[:,1]
    coefs=np.abs(a.named_steps['logisticregression'].coef_[0])
    leak_results.append([variant,roc_auc_score(y_test,probs),float(coefs.max()),float(np.median(np.delete(coefs,coefs.argmax())))])
pd.DataFrame(leak_results,columns=['variant','test_auc','largest_abs_coefficient','median_abs_other_coefficients']).to_csv('outputs/leakage_model_comparison.csv',index=False)

# Model families: all preprocessing remains inside each CV fold.
models=[('lr',LogisticRegression(max_iter=1000,random_state=SEED))]
for k in [3,5,7,9,11]: models.append((f'knn_k{k}',KNeighborsClassifier(n_neighbors=k,metric='euclidean')))
models.append(('knn_k7_manhattan',KNeighborsClassifier(n_neighbors=7,p=1,metric='minkowski')))
models.extend([
 ('dt_entropy',DecisionTreeClassifier(criterion='entropy',random_state=SEED)),
 ('dt_gini',DecisionTreeClassifier(criterion='gini',random_state=SEED)),
 ('dt_entropy_d4',DecisionTreeClassifier(criterion='entropy',max_depth=4,random_state=SEED)),
])
for n in [10,20,50,100]: models.append((f'rf_{n}',RandomForestClassifier(n_estimators=n,random_state=SEED)))
models.extend([
 ('gb_lr0.1',GradientBoostingClassifier(learning_rate=.1,max_depth=3,n_estimators=100,random_state=SEED)),
 ('gb_lr0.5',GradientBoostingClassifier(learning_rate=.5,max_depth=3,n_estimators=100,random_state=SEED)),
])
model_rows=[]
for name,est in models:
    t0=time.perf_counter()
    result=cross_validate(pipeline(est),X_train,y_train,cv=cv,scoring=['f1','roc_auc','accuracy'],return_train_score=True,n_jobs=None)
    elapsed=time.perf_counter()-t0
    def mean_std(k): return float(np.mean(result[k])),float(np.std(result[k],ddof=1))
    f1m,f1s=mean_std('test_f1'); aucm,aucs=mean_std('test_roc_auc'); accm,_=mean_std('test_accuracy'); trainm,_=mean_std('train_accuracy')
    model_rows.append([name,f1m,f1s,aucm,aucs,aucm-2*aucs,aucm+2*aucs,accm,trainm,float(np.mean(result['fit_time']))])
pd.DataFrame(model_rows,columns=['model','cv_f1_mean','cv_f1_std','cv_auc_mean','cv_auc_std','cv_auc_low','cv_auc_high','cv_accuracy_mean','train_accuracy_mean','fit_seconds_mean']).to_csv('outputs/model_comparison.csv',index=False)

# Logistic imbalance strategies. Fit imputation and scaling on train rows only.
imputer=SimpleImputer(strategy='median'); scaler=StandardScaler()
Xtr=scaler.fit_transform(imputer.fit_transform(X_train)); Xte=scaler.transform(imputer.transform(X_test))
strategies=[('none',LogisticRegression(max_iter=1000,random_state=SEED)),
            ('class_weight_balanced',LogisticRegression(max_iter=1000,random_state=SEED,class_weight='balanced'))]
imb=[]
for name,est in strategies:
    est.fit(Xtr,y_train); pred=est.predict(Xte); prob=est.predict_proba(Xte)[:,1]
    imb.append([name,accuracy_score(y_test,pred),precision_score(y_test,pred,zero_division=0),recall_score(y_test,pred),f1_score(y_test,pred),roc_auc_score(y_test,prob)])
sm=SMOTE(random_state=SEED); Xrs,yrs=sm.fit_resample(Xtr,y_train)
sm_est=LogisticRegression(max_iter=1000,random_state=SEED).fit(Xrs,yrs)
pred=sm_est.predict(Xte); prob=sm_est.predict_proba(Xte)[:,1]
imb.append(['smote',accuracy_score(y_test,pred),precision_score(y_test,pred,zero_division=0),recall_score(y_test,pred),f1_score(y_test,pred),roc_auc_score(y_test,prob)])
pd.DataFrame(imb,columns=['strategy','accuracy','precision','recall','f1','roc_auc']).to_csv('outputs/imbalance_comparison.csv',index=False)

# Plain logistic: test thresholds and choose F1 tie at lower threshold.
lr=pipeline(LogisticRegression(max_iter=1000,random_state=SEED)).fit(X_train,y_train)
test_prob=lr.predict_proba(X_test)[:,1]
thresholds=np.round(np.arange(.10,.701,.05),2)
tr_rows=[]
for th in thresholds:
    pred=(test_prob>=th).astype(int); tn,fp,fn,tp=confusion_matrix(y_test,pred,labels=[0,1]).ravel()
    precision=precision_score(y_test,pred,zero_division=0); recall=recall_score(y_test,pred,zero_division=0); f1=f1_score(y_test,pred,zero_division=0)
    net=int(tp)*.35*4800-(int(tp)+int(fp))*500
    tr_rows.append([th,int(tp),int(fp),int(fn),precision,recall,f1,net])
threshold_df=pd.DataFrame(tr_rows,columns=['threshold','tp','fp','fn','precision','recall','f1','net_value_inr'])
threshold_df.to_csv('outputs/threshold_table.csv',index=False)
net_idx=threshold_df.net_value_inr.idxmax(); threshold=float(threshold_df.loc[net_idx,'threshold'])
f1_max=threshold_df.f1.max(); f1_row=threshold_df.loc[threshold_df.f1==f1_max].sort_values('threshold').iloc[0]
json_write('outputs/chosen_threshold.json',{'threshold':threshold,'net_value_inr':float(threshold_df.loc[net_idx,'net_value_inr']),
 'f1_optimal_threshold':float(f1_row.threshold),'net_value_at_f1_optimal_inr':float(f1_row.net_value_inr)})

# Coefficients use training-fitted scaler; preserve encoded feature order.
coef=lr.named_steps['logisticregression'].coef_[0]
pd.DataFrame({'feature':X.columns,'coefficient':coef}).to_csv('outputs/lr_coefficients.csv',index=False)
# Out-of-fold probability for every subscriber, with same 5-fold shuffled stratification.
oof=cross_val_predict(pipeline(LogisticRegression(max_iter=1000,random_state=SEED)),X,y,cv=cv,method='predict_proba')[:,1]
bands=np.where(oof>=threshold,'High',np.where(oof>=threshold/2,'Medium','Low'))
scores=pd.DataFrame({'subscriber_id':df.subscriber_id,'churn_probability':np.round(oof,4),'risk_band':bands})
scores.to_csv('outputs/churn_scores.csv',index=False)
summary={'oof_roc_auc':float(roc_auc_score(y,oof)),'threshold':threshold,'rows_per_band':{},'churn_rate_per_band':{}}
for band in ['High','Medium','Low']:
    mask=bands==band
    summary['rows_per_band'][band]=int(mask.sum())
    summary['churn_rate_per_band'][band]=float(y.loc[mask].mean()) if mask.any() else None
json_write('outputs/churn_scores_summary.json',summary)
print('Part D model outputs written to outputs/.')
