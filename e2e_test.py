import json
import time
from pathlib import Path
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def run_e2e():
    base = Path(__file__).parent
    tc = json.loads((base / 'test_cases.json').read_text(encoding='utf-8'))['test_cases']
    results = []
    passed = 0
    for c in tc:
        # create a temporary text file containing the JSON claim input
        payload = json.dumps(c['input_data'])
        files = {'file': ('claim.json', payload, 'text/plain')}
        r = client.post('/upload', files=files)
        data = r.json()
        job = data.get('job_id')
        # poll /result until processed or decision file exists
        out = None
        for _ in range(20):
            rr = client.get(f'/result/{job}')
            if rr.status_code == 202:
                time.sleep(0.2)
                continue
            out = rr.json()
            break
        # Also check for decision file saved by process_file
        dec_path = Path('processed') / f"{job}_decision.json"
        decision = None
        if dec_path.exists():
            decision = json.loads(dec_path.read_text(encoding='utf-8'))
        else:
            decision = out
        expected = c['expected_output']
        ok = (decision.get('decision') == expected.get('decision')) and (int(decision.get('approved_amount',0)) == int(expected.get('approved_amount',0)) if 'approved_amount' in expected else True)
        results.append({'case_id': c['case_id'], 'expected': expected, 'actual': decision, 'pass': ok})
        if ok: passed += 1

    summary = {'total': len(tc), 'passed': passed, 'results': results}
    (base / 'e2e_results.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    run_e2e()
