import json
import os
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize('failure', ['', 'http', 'partial', 'empty'])
def test_refresh_script_batches_and_fails_visibly(tmp_path, failure):
    stub = tmp_path / 'curl'
    stub.write_text('''#!/usr/bin/env python3
import json, os, pathlib, sys
p = pathlib.Path(os.environ['CALL_LOG'])
args = sys.argv[1:]
assert '--fail' in args and '--max-time' in args and '--connect-timeout' in args
calls = p.read_text().splitlines() if p.exists() else []
p.write_text('\\n'.join(calls + [args[-1]]) + '\\n')
failure = os.environ['FAILURE']
if failure == 'http': sys.exit(22)
if '/events?' in args[-1]: print(json.dumps({'total': 0 if failure == 'empty' else 7}))
else:
 print(json.dumps({'has_more': len(calls) in [0, 3, 5], 'next_source': 1 if 'source_index=0' in args[-1] else None, 'partial': 1 if failure == 'partial' else 0}))
''')
    stub.chmod(0o755)
    log = tmp_path / 'calls'
    env = dict(os.environ, PATH=str(tmp_path)+os.pathsep+os.environ['PATH'], CIVICPULSE_API_URL='https://api.example', CIVICPULSE_API_KEY='secure-test-key', CALL_LOG=str(log), FAILURE=failure)
    result = subprocess.run(['bash', str(ROOT/'scripts/refresh-data.sh')], env=env, text=True, capture_output=True, timeout=20)
    assert (result.returncode == 0) == (failure == '')
    if not failure:
        assert 'Final /events total: 7' in result.stdout
        calls = log.read_text().splitlines()
        assert len(calls) == 8
        assert 'source_index=1' in calls[2]
        assert '/enrich?' in calls[3]
        assert '/events/rebuild?' in calls[5]
