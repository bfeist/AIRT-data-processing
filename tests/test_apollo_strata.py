"""Local transcript and flight plan inference without a live server."""
import io
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import _bootstrap  # noqa: E402,F401
import md_ai
import md_fp_structure as fp
import md_wording_ai as wording


def test_strata_defaults_and_empty_gateway(monkeypatch):
    monkeypatch.setattr(md_ai, 'load_env', lambda: {'STRATA_URL': 'http://localhost/v1'})
    assert md_ai.settings('strata')[2] == 'glimmer-ud-q4_k_xl'
    monkeypatch.setattr(md_ai.urllib.request, 'urlopen', lambda *a, **kw: io.BytesIO(b'{"data":[]}'))
    with pytest.raises(md_ai.BackendError, match='does not list'):
        md_ai.probe('strata')


def test_local_review_uses_only_selected_model(tmp_path, monkeypatch):
    env = {}
    monkeypatch.setattr(md_ai, 'load_env', lambda: env)
    monkeypatch.setattr(md_ai, 'AI_CACHE', tmp_path)
    monkeypatch.setattr(wording, 'AI_CACHE', tmp_path)
    for cache, field, read in [(md_ai.LabelCache, 'span_key', md_ai.cached_labels),
                               (wording.Cache, 'wording_key', wording.cached)]:
        records = cache('strata')
        for model in ('glimmer-ud-q4_k_xl', 'previous'):
            records.rows[model] = {field: 'one', 'key': model, 'model': model,
                                   'prompt_hash': wording.prompt_hash()}
        records.save()
        env.clear()
        assert read('strata')['one']['model'] == 'glimmer-ud-q4_k_xl'
        env['STRATA_MODEL'] = 'previous'
        assert read('strata')['one']['model'] == 'previous'
        env['STRATA_MODEL'] = 'other'
        assert read('strata') == {}
        assert len(cache('strata').rows) == 2


def test_flight_plan_uses_its_own_system_prompt(monkeypatch, tmp_path):
    monkeypatch.setattr(fp, 'CACHE', tmp_path / 'labels.jsonl')
    monkeypatch.setattr(fp, 'FP_DIAG', tmp_path / 'diagnostics')

    def stream(backend, prompt, schema, *, system):
        assert system == fp.SYSTEM != md_ai.SYSTEM
        row = dict(block_id='a', kind='activity', category='sleep', activity_group='a',
                   continues_from_previous_page=False, expansion='', confidence=1)
        return json.dumps({'rows': [row]}), {'finish_reason': 'stop'}

    monkeypatch.setattr(md_ai, 'stream', stream)
    rows, errors = fp.ai_label('strata', 'fixture', {'page_id': '1'}, {},
                               [dict(block_id='a', text='SLEEP', column='CDR')],
                               {}, [], fp.StructureCache(), [1])
    assert not errors and rows['a']['category'] == 'sleep'
