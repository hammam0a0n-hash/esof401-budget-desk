"""Verify real running services, Prometheus observations and Loki log search."""
import json, pathlib, time, urllib.parse, urllib.request

E = pathlib.Path('evidence')
E.mkdir(exist_ok=True)
def read(url, params=None, as_json=True):
    if params: url += '?' + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url,timeout=5) as r:
        b=r.read()
    return json.loads(b) if as_json else b.decode()
def eventually(label, f, timeout=120):
    end=time.monotonic()+timeout
    while True:
        try:
            result=f()
            if result: print(label+': OK', flush=True); return result
        except (OSError, ValueError, KeyError, AssertionError) as e:
            last=str(e)
        if time.monotonic() >= end: raise RuntimeError(label+' not ready')
        time.sleep(3)
def ready():
    eventually('App health',lambda:read('http://127.0.0.1:8080/health')['status']=='ok')
    eventually('Prometheus ready',lambda:read('http://127.0.0.1:9090/-/ready',as_json=False))
    eventually('Loki ready',lambda:read('http://127.0.0.1:3100/ready',as_json=False))
    eventually('Grafana health',lambda:read('http://127.0.0.1:3000/api/health')['database']=='ok')
def prom(expr):
    return read('http://127.0.0.1:9090/api/v1/query',{'query':expr})
def value(expr):
    results=prom(expr)['data']['result']
    return float(results[0]['value'][1]) if results else 0
def logs(level):
    return read('http://127.0.0.1:3100/loki/api/v1/query_range',{
        'query':'{app="budget-desk",student_name="Hammam Alnaqib",level="'+level+'"}',
        'start':str(time.time_ns()-1_800_000_000_000),'end':str(time.time_ns()),'limit':'30'})
def verify():
    queries={'up':'up{job="budget-desk"}','success':'sum(budget_http_requests_total{status=~"2.."})',
             'client_errors':'sum(budget_http_requests_total{status=~"4.."})',
             'service_errors':'sum(budget_http_requests_total{status=~"5.."})',
             'histogram':'budget_http_request_duration_seconds_count'}
    for key,expr in queries.items():
        eventually('Prometheus '+key,lambda expr=expr:value(expr)>0)
    for level in ('INFO','WARNING','ERROR'):
        eventually('Loki '+level,lambda level=level:logs(level)['data']['result'])
    dashboard=eventually('Provisioned Grafana dashboard',lambda:read('http://127.0.0.1:3000/api/dashboards/uid/budget-desk-esof401'))
    assert len(dashboard['dashboard']['panels'])>=2
    out={'prometheus':{k:prom(v) for k,v in queries.items()},'loki':{l:logs(l) for l in ('INFO','WARNING','ERROR')},'grafana_title':dashboard['dashboard']['title'],'grafana_panels':len(dashboard['dashboard']['panels'])}
    (E/'stack-verification.json').write_text(json.dumps(out,indent=2))
    print('Verified real service responses. Evidence saved.')
if __name__=='__main__':
    import sys
    ready()
    if '--ready-only' not in sys.argv: verify()
