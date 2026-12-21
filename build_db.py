"""Create and load data/care.db, then prove required constraints."""
import csv
import os
import sqlite3

DB = 'data/care.db'
os.makedirs('outputs', exist_ok=True)
if os.path.exists(DB):
    os.remove(DB)

con = sqlite3.connect(DB)
con.execute('PRAGMA foreign_keys = ON')
with open('schema.sql', encoding='utf-8') as f:
    con.executescript(f.read())


def rows(path):
    with open(path, newline='', encoding='utf-8') as f:
        yield from csv.DictReader(f)


def num(v):
    return None if v == '' else v

plans = list(rows('data/plans.csv'))
con.executemany('INSERT INTO plans VALUES (?,?,?,?,?)', [
    (r['plan_id'], r['plan_name'], r['line'], r['monthly_price_inr'], r['data_cap_gb']) for r in plans
])
con.executemany('INSERT INTO agents VALUES (?,?,?,?,?)', [
    (r['agent_id'], r['agent_name'], r['city'], r['hours_before'], r['hours_after']) for r in rows('data/agents.csv')
])
subscribers = list(rows('data/clean/subscribers.csv'))
sub_cols = ['subscriber_id','name','phone','city','plan_id','contract','tenure_months','monthly_charges_inr',
            'support_calls_30d','autopay','signup_date','cancellation_reason','retention_offer_declined','churned']
con.executemany('INSERT INTO subscribers (' + ','.join(sub_cols) + ') VALUES (' + ','.join('?' for _ in sub_cols) + ')', [
    tuple(num(('1' if r['autopay'].lower() == 'yes' else '0') if c == 'autopay' else r[c]) for c in sub_cols)
    for r in subscribers
])
tickets = list(rows('data/clean/tickets.csv'))
ticket_cols = ['ticket_id','subscriber_id','created_at','category','channel','priority','city','agent_id','resolution_hours','text']
con.executemany('INSERT INTO tickets (' + ','.join(ticket_cols) + ') VALUES (' + ','.join('?' for _ in ticket_cols) + ')', [
    tuple(num(r[c]) for c in ticket_cols) for r in tickets
])
con.executemany('INSERT INTO monthly_usage VALUES (?,?,?)', [
    (r['subscriber_id'],r['month'],r['data_gb']) for r in rows('data/clean/monthly_usage.csv')
])
con.commit()

with open('outputs/db_counts.csv','w',newline='',encoding='utf-8') as f:
    w=csv.writer(f); w.writerow(['table','rows'])
    for table in ['plans','subscribers','agents','tickets','monthly_usage']:
        w.writerow([table,con.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]])

s = subscribers[0]
base = (s['subscriber_id'],s['name'],s['phone'],s['city'],s['plan_id'],s['contract'],s['tenure_months'],
        s['monthly_charges_inr'],s['support_calls_30d'],1 if s['autopay'].lower()=='yes' else 0,
        num(s['signup_date']),num(s['cancellation_reason']),s['retention_offer_declined'],s['churned'])
insert_sub = 'INSERT INTO subscribers ('+','.join(sub_cols)+') VALUES ('+','.join('?' for _ in sub_cols)+')'
tests=[]

def attempt(name, values, expected=True):
    con.execute('SAVEPOINT test_insert')
    raised=False; message=''
    try:
        con.execute(insert_sub, values)
    except sqlite3.IntegrityError as e:
        raised=True; message=str(e)
    finally:
        con.execute('ROLLBACK TO test_insert'); con.execute('RELEASE test_insert')
    tests.append([name,str(raised).lower(),message])

unknown=list(base); unknown[0]='S9001'; unknown[2]='9000000001'; unknown[4]='P99'; attempt('fk_unknown_plan',unknown)
pkdup=list(base); pkdup[2]='9000000001'; attempt('pk_duplicate',pkdup)
phone=list(base); phone[0]='S9001'; attempt('unique_phone',phone)
nullname=list(base); nullname[0]='S9001'; nullname[2]='9000000003'; nullname[1]=None; attempt('not_null_name',nullname)
# Ticket FK test is exercised separately because it inserts a ticket.
con.execute('SAVEPOINT test_insert'); raised=False; message=''
try:
    t=tickets[0]
    con.execute('INSERT INTO tickets VALUES (?,?,?,?,?,?,?,?,?,?)',('T999999','S9999',t['created_at'],t['category'],t['channel'],t['priority'],t['city'],t['agent_id'],num(t['resolution_hours']),t['text']))
except sqlite3.IntegrityError as e:
    raised=True; message=str(e)
finally:
    con.execute('ROLLBACK TO test_insert'); con.execute('RELEASE test_insert')
tests.append(['fk_unknown_subscriber',str(raised).lower(),message])
con.execute('SAVEPOINT test_insert')
try:
    x=list(base); x[0]='SDEFAULT'; x[2]='9999999999'
    con.execute('INSERT INTO subscribers ('+','.join(sub_cols)+') VALUES ('+','.join('?' for _ in sub_cols)+')',x)
    country,calls=con.execute("SELECT country,support_calls_30d FROM subscribers WHERE subscriber_id='SDEFAULT'").fetchone()
finally:
    con.execute('ROLLBACK TO test_insert'); con.execute('RELEASE test_insert')
tests.append(['defaults','false',f'country={country};support_calls_30d={calls}'])
with open('outputs/constraint_tests.csv','w',newline='',encoding='utf-8') as f:
    w=csv.writer(f); w.writerow(['test','raised','message']); w.writerows(tests)
con.close()
print('Built data/care.db; counts and constraint tests written.')
