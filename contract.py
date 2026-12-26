"""Single extraction contract definition, prompt builder, strict parser and validator."""
import json
import re

CONTRACT={
 'reasoning':{'type':'string','rule':'one sentence'},
 'customer_name':{'type':'string_or_null'},
 'product':{'type':'string_or_null'},
 'issue_type':{'type':'string','allowed':['billing','technical','cancellation','other']},
 'urgency':{'type':'string','allowed':['urgent','normal','low']},
 'refund_requested':{'type':'boolean'},
 'amount_inr':{'type':'number_or_null'}
}

def clean_for_prompt(text):
    return ' '.join(str(text).replace('!','').split())

def build_prompt(text,feedback=''):
    pieces=['Write only valid JSON following this contract:',json.dumps(CONTRACT,ensure_ascii=False)]
    if feedback:
        pieces.append(feedback)
    pieces.append('MESSAGE: '+clean_for_prompt(text))
    return '\n'.join(pieces)

def parse(raw):
    try:
        obj=json.loads(raw)
    except (TypeError,json.JSONDecodeError) as e:
        raise ValueError('parse: response is not valid JSON') from e
    if not isinstance(obj,dict):
        raise ValueError('parse: response must be a JSON object')
    return obj

def check(result):
    problems=[]
    for key,spec in CONTRACT.items():
        if key not in result:
            problems.append(f'missing key: {key}')
            continue
        value=result[key]; typ=spec['type']
        ok=(isinstance(value,str) if typ=='string' else
            (value is None or isinstance(value,str)) if typ=='string_or_null' else
            isinstance(value,bool) if typ=='boolean' else
            (value is None or (isinstance(value,(int,float)) and not isinstance(value,bool))) if typ=='number_or_null' else False)
        if not ok:
            problems.append(f'{key} has wrong type; expected {typ}')
            continue
        if key=='reasoning' and isinstance(value,str) and len(re.findall(r'[.!?](?:\s|$)',value.strip())) != 1:
            problems.append('reasoning must be one sentence')
        if 'allowed' in spec and value not in spec['allowed']:
            problems.append(f'{key} value {value!r} is outside allowed values {spec["allowed"]}')
    extra=sorted(set(result)-set(CONTRACT))
    if extra: problems.append('unexpected keys: '+', '.join(extra))
    return problems
