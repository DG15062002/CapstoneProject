"""Reconcile SQLite, pandas and DuckDB results. SQLite rounds half away from zero;
# pandas uses ties-to-even, so exact half values can differ by 0.01 (e.g. S1861 q08).
"""
import csv, re, sqlite3, time
import numpy as np
import pandas as pd
import duckdb

con=sqlite3.connect('data/care.db')
con.execute('PRAGMA foreign_keys = ON')
queries=open('queries.sql',encoding='utf-8').read()
parts=re.split(r'^-- name: (\w+)\s*$',queries,flags=re.M)
sql={n:q.strip().rstrip(';') for n,q in zip(parts[1::2],parts[2::2])}
def getq(n): return pd.read_sql_query(sql[n],con)
def compare(a,b):
    if list(a.columns)!=list(b.columns) or len(a)!=len(b): return False
    for c in a.columns:
        if pd.api.types.is_numeric_dtype(a[c]) and pd.api.types.is_numeric_dtype(b[c]):
            if not np.allclose(a[c].astype(float),b[c].astype(float),atol=0.01+1e-9,rtol=0,equal_nan=True): return False
        else:
            if not a[c].fillna('').astype(str).equals(b[c].fillna('').astype(str)): return False
    return True

plans=pd.read_sql_query('select * from plans',con)
subs=pd.read_sql_query('select * from subscribers',con)
tickets=pd.read_sql_query('select * from tickets',con)
usage=pd.read_sql_query('select * from monthly_usage',con)
results={}
# q02 plan summary
b=subs.groupby('plan_id').agg(subscribers=('subscriber_id','count'),avg_charges_inr=('monthly_charges_inr','mean'),churn_rate_pct=('churned',lambda x:100*x.mean())).reset_index()
results['q02_plan_summary']=b[['plan_id','subscribers','avg_charges_inr','churn_rate_pct']]
# q03 includes plans with zero subscribers
b=plans[['plan_id','plan_name']].merge(subs.groupby('plan_id').subscriber_id.count().rename('subscribers'),on='plan_id',how='left').fillna({'subscribers':0}).sort_values('plan_id')
results['q03_plan_leftjoin']=b[['plan_id','plan_name','subscribers']].reset_index(drop=True)
# q05 using distinct Python sets
bill=set(tickets.loc[tickets.category=='billing','subscriber_id'].dropna())
router=set(tickets.loc[tickets.category=='router','subscriber_id'].dropna())
results['q05_set_operations']=pd.DataFrame([{'n_union_all':len(bill)+len(router),'n_union':len(bill|router),'n_intersect':len(bill&router),'n_billing_only':len(bill-router)}])
# q07 with pandas rank/cumcount
b=subs.sort_values(['city','monthly_charges_inr','subscriber_id'],ascending=[True,False,True]).copy()
b['row_num']=b.groupby('city').cumcount()+1
b['rnk']=b.groupby('city').monthly_charges_inr.rank(method='min',ascending=False).astype(int)
b['dense_rnk']=b.groupby('city').monthly_charges_inr.rank(method='dense',ascending=False).astype(int)
b['city_avg_charges_inr']=b.groupby('city').monthly_charges_inr.transform('mean')
results['q07_top_per_city']=b.loc[b.row_num<=3,['city','subscriber_id','monthly_charges_inr','row_num','rnk','dense_rnk','city_avg_charges_inr']].reset_index(drop=True)
# q08 via shift and rolling, chronological within subscriber
u=usage.sort_values(['subscriber_id','month']).copy()
u['usage_sep_gb']=u.groupby('subscriber_id').data_gb.shift(1)
u['usage_change_pct']=((u.data_gb-u.usage_sep_gb)/u.usage_sep_gb*100).round(2)
u['usage_3m_avg_gb']=u.groupby('subscriber_id').data_gb.rolling(3,min_periods=1).mean().reset_index(level=0,drop=True).round(2)
b=u[u.month=='2026-10'].rename(columns={'data_gb':'usage_oct_gb'})
results['q08_usage_trend']=b[['subscriber_id','usage_oct_gb','usage_sep_gb','usage_change_pct','usage_3m_avg_gb']].sort_values('subscriber_id').reset_index(drop=True)
recs=[]
for name,other in results.items():
    sq=getq(name)
    recs.append([name,'pandas',len(sq),len(other),str(compare(sq,other)).lower()])
# q07 DuckDB, passing DataFrames through duckdb.sql
start=time.perf_counter()
duck=duckdb.sql("""WITH ranked AS (
 SELECT city,subscriber_id,monthly_charges_inr,
 ROW_NUMBER() OVER(PARTITION BY city ORDER BY monthly_charges_inr DESC,subscriber_id) row_num,
 RANK() OVER(PARTITION BY city ORDER BY monthly_charges_inr DESC) rnk,
 DENSE_RANK() OVER(PARTITION BY city ORDER BY monthly_charges_inr DESC) dense_rnk,
 AVG(monthly_charges_inr) OVER(PARTITION BY city) city_avg_charges_inr FROM subs)
 SELECT city,subscriber_id,monthly_charges_inr,row_num,rnk,dense_rnk,city_avg_charges_inr FROM ranked WHERE row_num<=3 ORDER BY city,row_num""").df()
duck_seconds=time.perf_counter()-start
sq=getq('q07_top_per_city')
recs.append(['q07_top_per_city','duckdb',len(sq),len(duck),str(compare(sq,duck)).lower()])
with open('outputs/sql_pandas_reconciliation.csv','w',newline='',encoding='utf-8') as f:
    w=csv.writer(f);w.writerow(['query','engine','rows_sql','rows_other','match']);w.writerows(recs)
# q01 without pagination
q1=re.sub(r'\s+LIMIT\s+10\s+OFFSET\s+5\s*$', '',sql['q01_filter'],flags=re.I)
with open('outputs/q01_unpaged_rows.txt','w',encoding='utf-8') as f:f.write(str(len(pd.read_sql_query(q1,con)))+'\n')
# Informational elapsed wall times for q07/q08. DuckDB timings use DataFrame registration.
eng=[]
for name in ['q07_top_per_city','q08_usage_trend']:
    t=time.perf_counter(); getq(name); eng.append(['sqlite',name,time.perf_counter()-t])
    #t=time.perf_counter(); results[name]; eng.append(['pandas',name,time.perf_counter()-t])
    t=time.perf_counter()
    if name=='q07_top_per_city':
        timed=subs.sort_values(['city','monthly_charges_inr','subscriber_id'],ascending=[True,False,True]).copy()
        timed['row_num']=timed.groupby('city').cumcount()+1
        timed['rnk']=timed.groupby('city').monthly_charges_inr.rank(method='min',ascending=False)
        timed['dense_rnk']=timed.groupby('city').monthly_charges_inr.rank(method='dense',ascending=False)
        timed['city_avg_charges_inr']=timed.groupby('city').monthly_charges_inr.transform('mean')
        timed=timed.loc[timed.row_num<=3,['city','subscriber_id','monthly_charges_inr','row_num','rnk','dense_rnk','city_avg_charges_inr']]
    else:
        timed=usage.sort_values(['subscriber_id','month']).copy()
        timed['usage_sep_gb']=timed.groupby('subscriber_id').data_gb.shift(1)
        timed['usage_change_pct']=((timed.data_gb-timed.usage_sep_gb)/timed.usage_sep_gb*100).round(2)
        timed['usage_3m_avg_gb']=timed.groupby('subscriber_id').data_gb.rolling(3,min_periods=1).mean().reset_index(level=0,drop=True).round(2)
        timed=timed[timed.month=='2026-10']
    eng.append(['pandas',name,time.perf_counter()-t])
    if name=='q07_top_per_city': eng.append(['duckdb',name,duck_seconds])
    else:
        t=time.perf_counter()
        duckdb.sql("SELECT subscriber_id,data_gb AS usage_oct_gb,LAG(data_gb) OVER(PARTITION BY subscriber_id ORDER BY month) AS usage_sep_gb, ROUND(100.0*(data_gb-LAG(data_gb) OVER(PARTITION BY subscriber_id ORDER BY month))/NULLIF(LAG(data_gb) OVER(PARTITION BY subscriber_id ORDER BY month),0),2) AS usage_change_pct, ROUND(AVG(data_gb) OVER(PARTITION BY subscriber_id ORDER BY month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW),2) AS usage_3m_avg_gb FROM usage WHERE month='2026-10' ORDER BY subscriber_id").df()
        eng.append(['duckdb',name,time.perf_counter()-t])
with open('outputs/engine_comparison.csv','w',newline='',encoding='utf-8') as f:
    w=csv.writer(f);w.writerow(['engine','query','seconds']);w.writerows(eng)
con.close()
print('Reconciliation and engine timing reports written.')