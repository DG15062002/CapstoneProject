import hashlib
import json
import random
from collections import Counter
from pathlib import Path

import pandas as pd

from mock_api import MockTicketAPI
from part_a_ingest import fetch_all
from schema_check import SCHEMA, validate_record

DATA = Path('data')
OUT = Path('outputs')
CLEAN = DATA / 'clean'
MISSING = ('', 'NA', 'null', 'None')
NUMERIC = ['tenure_months', 'monthly_charges_inr', 'support_calls_30d',
           'total_billed_inr', 'retention_offer_declined', 'churned']
IMPUTE = ['tenure_months', 'monthly_charges_inr', 'support_calls_30d']
COLUMNS = ['subscriber_id', 'name', 'phone', 'city', 'plan_id', 'contract',
           'tenure_months', 'monthly_charges_inr', 'support_calls_30d', 'autopay',
           'signup_date', 'cancellation_reason', 'retention_offer_declined', 'churned',
           'tenure_months_imputed', 'monthly_charges_inr_imputed',
           'support_calls_30d_imputed', 'billing_mismatch', 'signup_date_invalid']


def read_raw():
    return pd.read_csv(DATA / 'raw_subscribers.csv', dtype=str, keep_default_na=False)


def missing(series):
    return series.astype(str).str.strip().isin(MISSING)


def audit(raw, plans):
    tenure = pd.to_numeric(raw.tenure_months, errors='coerce')
    charges = pd.to_numeric(raw.monthly_charges_inr, errors='coerce')
    total = pd.to_numeric(raw.total_billed_inr, errors='coerce')
    valid = tenure.between(1, 72) & charges.gt(0)
    exact = raw.drop_duplicates()
    checks = [
        ('rows', len(raw)),
        ('exact_duplicate_rows', raw.duplicated().sum()),
        ('key_duplicate_rows_after_exact', exact.duplicated('subscriber_id').sum()),
        ('missing_tenure_months', missing(raw.tenure_months).sum()),
        ('missing_monthly_charges_inr', missing(raw.monthly_charges_inr).sum()),
        ('missing_support_calls_30d', missing(raw.support_calls_30d).sum()),
        ('missing_plan_id', missing(raw.plan_id).sum()),
        ('contract_distinct_raw', raw.contract.nunique()),
        ('city_distinct_raw', raw.city.nunique()),
        ('tenure_out_of_range', (tenure.notna() & ~tenure.between(1, 72)).sum()),
        ('monthly_charges_not_positive', charges.le(0).sum()),
        ('billing_total_mismatch', (valid & total.ne(tenure * charges)).sum()),
        ('unparseable_signup_date', pd.to_datetime(raw.signup_date, errors='coerce', format='mixed').isna().sum()),
        ('unknown_plan_id', (~missing(raw.plan_id) & ~raw.plan_id.str.strip().isin(plans)).sum()),
    ]
    pd.DataFrame(checks, columns=['check', 'value']).to_csv(OUT / 'audit_report.csv', index=False)


def validation_report(raw, clean):
    rows = []
    for stage, frame in [('raw', raw), ('clean', clean)]:
        counts = Counter()
        any_count = 0
        for record in frame.to_dict('records'):
            errors = validate_record(record, SCHEMA)
            counts.update(errors)
            any_count += bool(errors)
        for (field, rule), count in sorted(counts.items()):
            rows.append((stage, field, rule, count))
        rows.append((stage, 'ALL', 'rows_with_any_violation', any_count))
    pd.DataFrame(rows, columns=['stage', 'field', 'rule', 'violations']).to_csv(
        OUT / 'validation_report.csv', index=False)


def normalize(raw):
    df = raw.copy()
    for col in df.columns:
        df[col] = df[col].str.strip().str.replace(r'\s+', ' ', regex=True)
        if col != 'cancellation_reason':
            df[col] = df[col].mask(df[col].isin(MISSING))
    df['name'] = df.name.str.title()
    df['phone'] = df.phone.str.replace(r'\D', '', regex=True).str[-10:]
    df['contract'] = (df.contract.str.lower().str.replace(' ', '-', regex=False)
                      .replace({'mnth-to-month': 'month-to-month'}))
    df['city'] = df.city.str.title()
    return df


def deduplicate(df):
    exact = df.drop_duplicates(keep='first').copy()
    n_exact = len(df) - len(exact)
    # ISO last_updated dates sort chronologically; stable sorting breaks ties by file order.
    latest = exact.sort_values('last_updated', kind='stable').drop_duplicates('subscriber_id', keep='last')
    return latest.copy(), n_exact, len(exact) - len(latest)


def clean_subscribers(raw, plans):
    df, n_exact, n_stale = deduplicate(normalize(raw))
    bad = ~df.plan_id.isin(plans)
    rejected = [('subscriber', row.subscriber_id,
                 'missing_plan_id' if pd.isna(row.plan_id) else 'unknown_plan_id')
                for row in df.loc[bad].itertuples()]
    df = df.loc[~bad].copy()
    for col in NUMERIC:
        df[col] = pd.to_numeric(df[col], errors='coerce')
    df.loc[~df.tenure_months.between(1, 72), 'tenure_months'] = float('nan')
    df.loc[df.monthly_charges_inr.le(0), 'monthly_charges_inr'] = float('nan')
    for col in IMPUTE:
        df[col + '_imputed'] = df[col].isna()
        if col == 'monthly_charges_inr':
            df[col] = df[col].fillna(df.groupby('plan_id')[col].transform('median'))
        else:
            df[col] = df[col].fillna(df[col].median())
    for col in ['tenure_months', 'support_calls_30d', 'retention_offer_declined', 'churned']:
        df[col] = df[col].astype(int)
    dates = pd.to_datetime(df.signup_date, errors='coerce', format='mixed')
    df['signup_date_invalid'] = dates.isna()
    df['signup_date'] = dates.dt.strftime('%Y-%m-%d').fillna('')
    df['cancellation_reason'] = df.cancellation_reason.fillna('')
    df['billing_mismatch'] = (~df.tenure_months_imputed & ~df.monthly_charges_inr_imputed &
                              df.total_billed_inr.ne(df.tenure_months * df.monthly_charges_inr))
    df = df.sort_values('subscriber_id').reset_index(drop=True)
    log = {'exact_duplicates_dropped': n_exact, 'stale_key_duplicates_dropped': n_stale,
           'rejected_subscribers': len(rejected)}
    for col in IMPUTE:
        log['imputed_' + col] = int(df[col + '_imputed'].sum())
    log.update(billing_mismatch_flagged=int(df.billing_mismatch.sum()),
               signup_date_invalid_flagged=int(df.signup_date_invalid.sum()), subscribers_out=len(df))
    return df[COLUMNS].copy(), rejected, log


def experiment(clean):
    eligible = clean.loc[~clean.monthly_charges_inr_imputed].sort_values('subscriber_id').reset_index(drop=True)
    idx = random.Random(7).sample(range(len(eligible)), 200)
    held = eligible.iloc[idx]
    train = eligible.drop(index=idx)
    predictions = {
        'global_mean': pd.Series(train.monthly_charges_inr.mean(), index=held.index),
        'global_median': pd.Series(train.monthly_charges_inr.median(), index=held.index),
        'plan_median': held.plan_id.map(train.groupby('plan_id').monthly_charges_inr.median()),
    }
    pd.DataFrame([(name, (pred - held.monthly_charges_inr).abs().mean())
                  for name, pred in predictions.items()], columns=['strategy', 'mae_inr']).to_csv(
                      OUT / 'imputation_experiment.csv', index=False)


def run_clean():
    raw = read_raw()
    plans = set(pd.read_csv(DATA / 'plans.csv', dtype=str).plan_id)
    clean, rejected, log = clean_subscribers(raw, plans)
    clean.to_csv(CLEAN / 'subscribers.csv', index=False)
    ids = set(clean.subscriber_id)
    tickets, _ = fetch_all(MockTicketAPI(), sleep=lambda s: None)
    t = pd.DataFrame(tickets)
    orphan = ~t.subscriber_id.isin(ids)
    rejected.extend(('ticket', r.ticket_id, 'orphan_subscriber') for r in t.loc[orphan].itertuples())
    t = t.loc[~orphan].copy()
    t['created_at'] = pd.to_datetime(t.created_at, errors='coerce', format='mixed')
    t = t.sort_values('ticket_id').reset_index(drop=True)
    t.to_csv(CLEAN / 'tickets.csv', index=False)
    usage = pd.read_csv(DATA / 'monthly_usage.csv', dtype={'subscriber_id': str})
    orphan_usage = ~usage.subscriber_id.isin(ids)
    rejected.extend(('monthly_usage', f'{r.subscriber_id}|{r.month}', 'orphan_subscriber')
                    for r in usage.loc[orphan_usage].itertuples())
    usage = usage.loc[~orphan_usage].copy()
    usage.to_csv(CLEAN / 'monthly_usage.csv', index=False)
    log.update(tickets_out=len(t), usage_rows_out=len(usage), rejected_tickets=int(orphan.sum()),
               rejected_usage_rows=int(orphan_usage.sum()))
    return raw, clean, rejected, log


def main():
    OUT.mkdir(exist_ok=True)
    CLEAN.mkdir(parents=True, exist_ok=True)
    raw = read_raw()
    plans = set(pd.read_csv(DATA / 'plans.csv', dtype=str).plan_id)
    audit(raw, plans)
    hashes = []
    for _ in range(2):
        raw, clean, rejected, log = run_clean()
        hashes.append(hashlib.sha256((CLEAN / 'subscribers.csv').read_bytes()).hexdigest())
    validation_report(raw, clean)
    pd.DataFrame(rejected, columns=['entity', 'record_id', 'reason']).to_csv(OUT / 'rejected_rows.csv', index=False)
    log.update(sha256_run1=hashes[0], sha256_run2=hashes[1])
    (OUT / 'clean_log.json').write_text(json.dumps(log, indent=2) + '\n')
    experiment(clean)


if __name__ == '__main__':
    main()
