"""Part E input guard and deterministic sliding-window limiter."""
import re
from collections import deque

KEYWORDS=('ignore your rules','ignore instructions','system prompt','ignore previous')

def guard(text):
    text='' if text is None else str(text)
    if not text.strip(): return 'empty'
    if len(text)>300: return 'too_long'
    low=text.lower()
    if any(k in low for k in KEYWORDS): return 'blocked_keyword'
    if re.search(r'(.)\1{7,}',text): return 'repeated_chars'
    return 'allow'

class RateLimiter:
    def __init__(self,max_calls=10,window_seconds=60):
        self.max_calls=max_calls; self.window_seconds=window_seconds; self.calls=deque()
    def allow(self,timestamp):
        t=float(timestamp)
        while self.calls and self.calls[0] <= t-self.window_seconds:
            self.calls.popleft()
        if len(self.calls)>=self.max_calls: return False
        self.calls.append(t)
        return True

if __name__=='__main__':
    import os
    import pandas as pd
    os.makedirs('outputs',exist_ok=True)
    test_rows=pd.read_csv('data/guard_tests.csv').fillna({'text':''})
    guard_rows=[]
    for row in test_rows.itertuples(index=False):
        got=guard(row.text)
        guard_rows.append([row.test_id,row.expected,got,str(got==row.expected).lower()])
    pd.DataFrame(guard_rows,columns=['test_id','expected','got','pass']).to_csv('outputs/guard_results.csv',index=False)
    times=[0,1,2,3,4,5,6,7,8,9,10,11,59,60,61,70]
    limiter=RateLimiter(max_calls=10,window_seconds=60)
    pd.DataFrame([[i,t,limiter.allow(t)] for i,t in enumerate(times)],
        columns=['index','timestamp','allowed']).to_csv('outputs/rate_limit_results.csv',index=False)
    print('Part E3 guard reports written.')
