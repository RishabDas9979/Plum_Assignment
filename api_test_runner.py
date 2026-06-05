from fastapi.testclient import TestClient
from app.main import app
import json

client = TestClient(app)

def run_api_tests():
    tc = client.get('/test_cases').json()['test_cases']
    results = []
    passed = 0
    for c in tc:
        inp = c['input_data']
        expected = c['expected_output']
        r = client.post('/adjudicate', json=inp)
        out = r.json()
        ok = (out.get('decision') == expected.get('decision')) and (int(out.get('approved_amount',0)) == int(expected.get('approved_amount',0)) if 'approved_amount' in expected else True)
        results.append({'case_id': c['case_id'], 'expected': expected, 'actual': out, 'pass': ok})
        if ok: passed += 1
    summary = {'total': len(tc), 'passed': passed, 'results': results}
    print(json.dumps(summary, indent=2))
    with open('test_results_api.json','w',encoding='utf-8') as f:
        json.dump(summary,f,indent=2)

if __name__ == '__main__':
    run_api_tests()
