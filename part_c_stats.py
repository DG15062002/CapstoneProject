"""Part C statistical analysis; run from the repository root."""
import json
import os
import numpy as np
import pandas as pd
from scipy import stats

os.makedirs('outputs', exist_ok=True)
tickets = pd.read_csv('data/clean/tickets.csv')
closed = tickets.loc[tickets['resolution_hours'].notna()].copy()
values = closed['resolution_hours'].to_numpy(dtype=float)
mean = float(np.mean(values))
std_pop = float(np.std(values, ddof=0))
std_sample = float(np.std(values, ddof=1))
s = pd.Series(values)
q1, q3 = s.quantile([.25, .75])

pd.DataFrame([
    ('n', len(values)), ('mean', mean), ('median', float(s.median())),
    ('std_sample', std_sample), ('std_population', std_pop), ('skew', float(s.skew())),
    ('q1', float(q1)), ('q3', float(q3))
], columns=['metric','value']).to_csv('outputs/descriptives.csv', index=False)

rows=[]
iqr=float(q3-q1)
for k in (1.0,1.5,3.0):
    rows.append([f'IQR_{k:.1f}',k,int((values > q3+k*iqr).sum())])
z_count=int((np.abs((values-mean)/std_pop)>3).sum())
rows.append(['z_score',3,z_count])
pd.DataFrame(rows,columns=['method','parameter','count']).to_csv('outputs/outliers.csv',index=False)

# Sample sizes and city total-variation distance.
pop_city=closed['city'].value_counts(normalize=True)
def sample_row(method, sample):
    shares=sample['city'].value_counts(normalize=True)
    tvd=.5*sum(abs(float(shares.get(c,0))-float(pop_city.get(c,0))) for c in set(pop_city.index)|set(shares.index))
    return [method,len(sample),abs(float(sample.resolution_hours.mean())-mean),tvd]
srs=closed.sample(400,random_state=7)
strat=closed.groupby('city',group_keys=False).sample(frac=400/len(closed),random_state=7)
convenience=closed.sort_values(['city','ticket_id']).head(400)
pd.DataFrame([sample_row('srs',srs),sample_row('stratified',strat),sample_row('convenience',convenience)],
 columns=['method','n','mean_error','city_tvd']).to_csv('outputs/sampling.csv',index=False)

rng=np.random.default_rng(42)
means=np.array([rng.choice(values,size=50,replace=True).mean() for _ in range(500)])
emp=float(means.std(ddof=1)); theoretical=std_pop/np.sqrt(50)
with open('outputs/clt.json','w',encoding='utf-8') as f:
    json.dump({'empirical_sd_of_means':emp,'theoretical_se':float(theoretical),'ratio':float(emp/theoretical),
               'skew_of_means':float(pd.Series(means).skew()),'skew_of_population':float(s.skew())},f,indent=2)

alpha=.05
ht=[]
def record(test_id,description,statistic,df,p):
    ht.append([test_id,description,float(statistic),df,float(p),'reject_H0' if p<alpha else 'fail_to_reject_H0'])
# T1 one sample, formula computed explicitly with sample standard deviation.
t1=(mean-24)/(std_sample/np.sqrt(len(values)))
record('T1','One-sample mean resolution_hours vs 24 hours, two-sided',t1,len(values)-1,2*stats.t.sf(abs(t1),len(values)-1))
# T2 independent weekday/weekend; requested SE and pooled df simplification.
dates=pd.to_datetime(closed.created_at)
weekday=closed.loc[dates.dt.dayofweek<5,'resolution_hours'].to_numpy(float)
weekend=closed.loc[dates.dt.dayofweek>=5,'resolution_hours'].to_numpy(float)
n1,n2=len(weekday),len(weekend); s1=np.std(weekday,ddof=1); s2=np.std(weekend,ddof=1)
t2=(weekday.mean()-weekend.mean())/np.sqrt(s1*s1/n1+s2*s2/n2); df2=n1+n2-2
record('T2','Weekday vs weekend mean resolution_hours, two-sided',t2,df2,2*stats.t.sf(abs(t2),df2))
# T3 paired agent comparison.
agents=pd.read_csv('data/agents.csv'); diff=(agents.hours_before-agents.hours_after).to_numpy(float)
t3=diff.mean()/(diff.std(ddof=1)/np.sqrt(len(diff)))
record('T3','Paired agent hours_before minus hours_after, two-sided',t3,len(diff)-1,2*stats.t.sf(abs(t3),len(diff)-1))
# T4 one-way ANOVA, four metro cities.
metros=['Bengaluru','Delhi','Hyderabad','Mumbai']
groups=[closed.loc[closed.city==c,'resolution_hours'].to_numpy(float) for c in metros]
fstat,p4=stats.f_oneway(*groups)
record('T4','One-way ANOVA of closed resolution_hours across four metro cities',fstat,len(metros)-1,p4)
# T5 chi-square channel x city independence.
ct=pd.crosstab(closed.loc[closed.city.isin(metros),'city'],closed.loc[closed.city.isin(metros),'channel'])
chi,p5,df5,_=stats.chi2_contingency(ct,correction=False)
record('T5','Chi-square independence of metro city and ticket channel',chi,int(df5),p5)
pd.DataFrame(ht,columns=['test_id','description','statistic','df','p_value','decision']).to_csv('outputs/hypothesis_tests.csv',index=False)

ci=[]
for city in metros:
    vals=closed.loc[closed.city==city,'resolution_hours'].to_numpy(float); n=len(vals)
    m=float(vals.mean()); margin=stats.t.ppf(.975,n-1)*np.std(vals,ddof=1)/np.sqrt(n)
    ci.append([city,n,m,m-margin,m+margin])
pd.DataFrame(ci,columns=['city','n','mean','ci_low','ci_high']).to_csv('outputs/confidence_intervals.csv',index=False)

err=[]
for true_mean,n in [(24,40),(28,40),(24,160),(28,160)]:
    shifted=values+(true_mean-mean)
    rng=np.random.default_rng(11); critical=stats.t.ppf(.975,n-1); rejects=0
    for _ in range(2000):
        sample=rng.choice(shifted,size=n,replace=True)
        t=(sample.mean()-24)/(sample.std(ddof=1)/np.sqrt(n))
        rejects += abs(t)>critical
    err.append([true_mean,n,rejects/2000])
pd.DataFrame(err,columns=['true_mean','sample_size','rejection_rate']).to_csv('outputs/error_rates.csv',index=False)
print('Part C statistics written to outputs/.')
