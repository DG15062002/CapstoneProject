"""Run deterministic ticket extraction trade-offs with the offline mock."""
import csv, os, json
import pandas as pd
from contract import clean_for_prompt,build_prompt,parse,check
from mock_llm import mock_extract

os.makedirs('outputs',exist_ok=True)
tickets=pd.read_csv('data/clean/tickets.csv').sort_values('ticket_id').head(300).copy()
tickets['clean_text']=tickets.text.map(clean_for_prompt)

def extract(ticket_id,text,max_attempts):
    feedback=''; last_reason=''
    for attempt in range(1,max_attempts+1):
        prompt=build_prompt(text,feedback)
        raw=mock_extract(prompt,ticket_id,attempt)
        try:
            result=parse(raw)
        except ValueError as e:
            last_reason='parse'; feedback='Your previous response was invalid: the reply was not a valid JSON object (parse failure).'
            continue
        problems=check(result)
        if not problems:
            return {'status':'accepted','attempts':attempt,'failure_reason':'','result':result}
        last_reason='validation: '+'; '.join(problems)
        feedback='Your previous response was invalid: '+last_reason
    return {'status':'rejected','attempts':max_attempts,'failure_reason':last_reason,'result':None}

trade=[]
for limit in [1,2,3]:
    accepted=rejected=calls=chars=0
    for row in tickets.itertuples(index=False):
        feedback=''
        for attempt in range(1,limit+1):
            prompt=build_prompt(row.clean_text,feedback); chars+=len(prompt); calls+=1
            try: result=parse(mock_extract(prompt,row.ticket_id,attempt))
            except ValueError as e:
                feedback='Your previous response was invalid: the reply was not a valid JSON object (parse failure).'; continue
            problems=check(result)
            if not problems:
                accepted+=1; break
            feedback='Your previous response was invalid: validation: '+'; '.join(problems)
        else:
            rejected+=1
    trade.append([limit,accepted,rejected,calls/len(tickets),chars])
pd.DataFrame(trade,columns=['max_attempts','accepted','rejected','mean_attempts','prompt_chars']).to_csv('outputs/extraction_tradeoff.csv',index=False)

results=[]; agreements=0; accepted=0
mapping={'billing':'billing','router':'technical','roaming':'technical','sim':'technical','cancellation':'cancellation','other':'other'}
for row in tickets.itertuples(index=False):
    out=extract(row.ticket_id,row.clean_text,2)
    issue=out['result']['issue_type'] if out['result'] else ''
    results.append([row.ticket_id,out['status'],out['attempts'],out['failure_reason'],issue,out['result']['urgency'] if out['result'] else ''])
    if out['result']:
        accepted+=1; agreements+=issue==mapping.get(str(row.category).lower(),'other')
pd.DataFrame(results,columns=['ticket_id','status','attempts','failure_reason','issue_type','urgency']).to_csv('outputs/extraction_results.csv',index=False)
before=sum(len(str(t)) for t in tickets.text); after=sum(len(t) for t in tickets.clean_text)
json.dump({'chars_before':before,'chars_after':after,'reduction_pct':100*(before-after)/before},open('outputs/prompt_cleaning.json','w'),indent=2)
json.dump({'accepted':accepted,'issue_type_agreement':agreements/accepted if accepted else 0},open('outputs/extraction_quality.json','w'),indent=2)
print('Part E1 extraction reports written.')
