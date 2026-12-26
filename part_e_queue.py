"""Build urgency-only and risk-aware top-25 ticket queues."""
import json,os
import pandas as pd
os.makedirs('outputs',exist_ok=True)
ex=pd.read_csv('outputs/extraction_results.csv')
ex=ex[ex.status=='accepted'].copy()
tickets=pd.read_csv('data/clean/tickets.csv')
scores=pd.read_csv('outputs/churn_scores.csv')
features=pd.read_csv('outputs/subscriber_features.csv')
base=ex.merge(tickets[['ticket_id','subscriber_id','created_at']],on='ticket_id',how='inner',validate='one_to_one')
base=base.merge(scores[['subscriber_id','churn_probability','risk_band']],on='subscriber_id',how='left',validate='many_to_one')
base['urgency_rank']=base.urgency.map({'urgent':0,'normal':1,'low':2})
base['risk_rank']=base.risk_band.map({'High':0,'Medium':1,'Low':2})
base['created_at']=pd.to_datetime(base.created_at)
urgency=base.sort_values(['urgency_rank','created_at','ticket_id']).head(25).copy()
risk=base.sort_values(['urgency_rank','risk_rank','created_at','ticket_id']).head(25).copy()
risk[['ticket_id','subscriber_id','urgency','issue_type','risk_band','churn_probability']].to_csv('outputs/priority_queue.csv',index=False)
churn=dict(zip(features.subscriber_id,features.churned))
def evaluate(q):
    ids=q.subscriber_id.drop_duplicates().tolist()
    return len(ids),float(pd.Series([int(churn[x]) for x in ids]).mean()) if ids else 0.0
ud,ur=evaluate(urgency); rd,rr=evaluate(risk)
base_rate=float(features.churned.mean())
json.dump({'base_churn_rate':base_rate,'urgency_only_distinct_subscribers':ud,'urgency_only_churn_rate':ur,
 'risk_aware_distinct_subscribers':rd,'risk_aware_churn_rate':rr,'risk_aware_lift':rr/base_rate if base_rate else None,
 'urgency_only_low_band_tickets':int((urgency.risk_band=='Low').sum())},open('outputs/queue_evaluation.json','w'),indent=2)
print('Part E5 priority queue and evaluation written.')
