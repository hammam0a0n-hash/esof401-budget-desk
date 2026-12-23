"""Generate repeatable local demo traffic. Each response is asserted."""
import json, sys, time, urllib.request, urllib.error

BASE = 'http://127.0.0.1:8080'
def request(path, status, data=None):
    req = urllib.request.Request(BASE + path, data=json.dumps(data).encode() if data is not None else None,
        headers={'Content-Type':'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=4) as r:
            result = r.status
    except urllib.error.HTTPError as e:
        result = e.code
    assert result == status, f'{path}: expected {status}, got {result}'
    print(f'{req.get_method():4} {path:34} {result}', flush=True)
def main():
    request('/health', 200)
    request('/', 200)
    request('/api/expenses', 200)
    request('/api/expenses', 201, {'category':'Demo stationery','amount_try':250})
    request('/api/expenses', 400, {'category':'','amount_try':-5})
    request('/not-found', 404)
    request('/api/expenses?demo_error=1', 503)
    for n in range(18):
        request('/api/expenses?delay_ms='+str([10,75,150][n%3]), 200)
        if n%5==0: request('/api/expenses?demo_error=1',503)
        time.sleep(0.5)
    print('All traffic checks passed.')
if __name__ == '__main__': main()
