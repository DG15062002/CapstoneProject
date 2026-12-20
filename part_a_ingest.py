import json
import os
import time
from pathlib import Path

import requests
from mock_api import MockTicketAPI


def fetch_all(api, per_page=50, sleep=time.sleep):
    token = os.environ.get('CARE_API_TOKEN', 'demo-key')
    headers = {'Authorization': f'Bearer {token}'}
    rows = []
    stats = dict(api_calls=0, pages_with_data=0, rate_limited_429=0,
                 timeouts=0, simulated_wait_seconds=0)
    page = 1
    while True:
        failures = 0
        while True:
            stats['api_calls'] += 1
            delay = 2 ** failures
            try:
                response = api.get(page=page, per_page=per_page, headers=headers)
            except requests.exceptions.Timeout:
                stats['timeouts'] += 1
            else:
                if response.status_code in (400, 401):
                    raise RuntimeError(f'HTTP {response.status_code}')
                if response.status_code == 429:
                    stats['rate_limited_429'] += 1
                    retry_after = response.headers.get('Retry-After')
                    if retry_after is not None:
                        delay = float(retry_after)
                elif response.ok:
                    batch = response.json()
                    break
                else:
                    raise RuntimeError(f'HTTP {response.status_code}')
            failures += 1
            if failures >= 5:
                raise RuntimeError(f'Five consecutive failures on page {page}')
            stats['simulated_wait_seconds'] += delay
            sleep(delay)
        if not batch:
            break
        stats['pages_with_data'] += 1
        rows.extend(batch)
        page += 1
    seen = set()
    unique = []
    for row in rows:
        if row['ticket_id'] not in seen:
            seen.add(row['ticket_id'])
            unique.append(row)
    stats.update(raw_rows_fetched=len(rows), unique_tickets=len(unique),
                 duplicates_removed=len(rows) - len(unique))
    return unique, stats


def main():
    rows, stats = fetch_all(MockTicketAPI(), sleep=lambda s: None)
    # Exercise the same client error path with a fresh API and no credentials.
    class NoAuth:
        def __init__(self):
            self.api = MockTicketAPI()
            self.status = None
        def get(self, **kwargs):
            kwargs['headers'] = {}
            response = self.api.get(**kwargs)
            self.status = response.status_code
            return response
    unauth = NoAuth()
    try:
        fetch_all(unauth, sleep=lambda s: None)
    except RuntimeError:
        if unauth.status != 401:
            raise
    stats['auth_failure_status'] = unauth.status
    stats['auth_failure_retried'] = unauth.api.calls > 1
    Path('outputs').mkdir(exist_ok=True)
    Path('outputs/ingest_report.json').write_text(json.dumps(stats, indent=2) + '\n')


if __name__ == '__main__':
    main()
