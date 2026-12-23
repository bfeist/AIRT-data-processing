"""Assess one channel's distinctive speech on HGX, with a local Strata fallback.

The HGX connection comes from Pi's hgx-emss-proxy provider. Strata uses
``AIRT_STRATA_URL``, ``AIRT_STRATA_API_KEY`` and ``AIRT_STRATA_MODEL``.
A response is accepted only when it finishes with ``finish_reason: stop`` and
parses against the schema. Each streamed token is passed to ``on_delta`` so the dashboard
can show the reasoning and answer live.

The model is blind to the delivered channel number and filename label: it sees the
recorder's track sheet (true positions and roles) and excerpts of the channel's speech.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import os
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
PROMPT_VERSION = 'channelid-strata-v1'
DEFAULT_MODEL = 'glimmer-ud-q4_k_xl'
HGX_MODEL = 'thinkingmachines/Inkling-2-Small'
PI_MODELS = Path.home() / '.pi' / 'agent' / 'models.json'
DEFAULT_URL = 'http://192.168.0.2:47832/v1'

SYSTEM = (
    'You are an expert on Apollo-era Mission Control (MOCR) voice loops and console positions. '
    'You identify which console position or loop a recorded track belongs to from the content of '
    'its speech. You return only the requested JSON.')

GUIDE = """Each track of this 30-track historical recorder recorded one console position or loop.
A track normally carries (a) the console operator's own conversations on the loops they had keyed,
(b) whatever that console was monitoring, and (c) faint bleed from physically adjacent tracks.
Air-to-ground and the flight director loop are heard on many tracks at once; such broadcast lines
have already been removed from the excerpt, so the lines below are what is distinctive about this
track. A line marked {also on N other tracks} was heard on a few other tracks at the same time
(shared loop or adjacent-track bleed) and is weaker evidence.

Clues: who is addressed and who answers ("FIDO, Flight" means Flight is calling FIDO; the speaker
answering "Go" is FIDO), the call signs used by this console when they key up, the subject matter
(trajectory, cryo, recovery ships, network sites, command loads, telemetry formats, solar flares,
biomedical data...), and readouts of the track sheet ("Channel 14, CAPCOM left, position 3010")
which are made only on the voice annotation track. A track whose position is not on this sheet,
a time-code track, or an empty track has no own speech or only faint bleed: use channel 0 for that.

Return JSON:
{"candidates": [{"channel": <0-30>, "p": <probability>} ...up to 6, most likely first, p summing to <= 1],
 "summary": "<one or two sentences: what this track is and why>",
 "callsigns": ["<call signs this track's operator uses or is addressed by>"],
 "evidence": ["<up to 5 short quotes with their time stamps that decide it>"]}"""


class BackendError(RuntimeError):
    pass


class HGXUnavailable(BackendError):
    """Access failed. A malformed assessment is a separate error."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None  # Never forward Pi credentials to another endpoint.


def hgx_settings():
    try:
        provider = json.loads(PI_MODELS.read_bytes())['providers']['hgx-emss-proxy']
        url = provider['baseUrl'].strip().rstrip('/')
        value = provider['apiKey'].strip()
        key = os.environ.get(value, value)
        listed = any(m.get('id') == HGX_MODEL for m in provider['models'])
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        raise HGXUnavailable('Pi HGX provider unavailable') from None
    if not listed or not url.startswith('https://') or not key or key.startswith('!'):
        raise HGXUnavailable('Pi HGX model or credentials unavailable')
    return url, key, HGX_MODEL


@contextmanager
def _open_hgx(request, timeout):
    try:
        with urllib.request.build_opener(_NoRedirect()).open(request, timeout=timeout) as response:
            yield response
    except urllib.error.HTTPError as exc:
        if 300 <= exc.code < 400 or exc.code in (401, 403, 404, 408, 429) or exc.code >= 500:
            raise HGXUnavailable(f'HGX access failed (HTTP {exc.code})') from None
        raise BackendError(f'HGX request rejected (HTTP {exc.code})') from None
    except (OSError, http.client.HTTPException):
        raise HGXUnavailable('HGX connection unavailable') from None


def preferred_model():
    """Resolve the model before building prompt keys or acquiring the local GPU."""
    try:
        url, key, model = hgx_settings()
        request = urllib.request.Request(url + '/models', headers={'Authorization': f'Bearer {key}'})
        with _open_hgx(request, 8) as response:
            if any(item.get('id') == model for item in json.load(response)['data']):
                return model
    except (HGXUnavailable, ValueError, KeyError, TypeError, AttributeError):
        pass
    return model_id()


def load_env(path: Path = REPO / '.env') -> dict:
    values = {}
    if path.is_file():
        for line in path.read_text(encoding='utf-8').splitlines():
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                key, value = line.split('=', 1)
                values[key.strip()] = value.strip().strip('"').strip("'")
    values.update({k: v for k, v in os.environ.items() if k.startswith('AIRT_STRATA_')})
    return values


def model_id(env=None):
    """Use the shared Strata setting for both cache keys and inference."""
    if env is None:
        env = load_env()
    return env.get('AIRT_STRATA_MODEL', '').strip() or DEFAULT_MODEL


def settings():
    env = load_env()
    url, key = env.get('AIRT_STRATA_URL', DEFAULT_URL), env.get('AIRT_STRATA_API_KEY', '')
    model = model_id(env)
    if not url:
        raise BackendError('Expected a Strata endpoint')
    return url.rstrip('/'), key, model


def probe():
    url, key, model = settings()
    request = urllib.request.Request(url + '/models', headers={'Authorization': f'Bearer {key}'} if key else {})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            ids = [m.get('id') for m in json.load(response).get('data', [])]
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise BackendError(f'Strata endpoint {url} unreachable: {exc}') from exc
    if model not in ids:
        raise BackendError(f'Strata does not list model {model!r}; it offers {ids}')
    return model


def schema():
    cand = {'type': 'object', 'properties': {'channel': {'type': 'integer', 'minimum': 0, 'maximum': 30},
                                             'p': {'type': 'number', 'minimum': 0, 'maximum': 1}},
            'required': ['channel', 'p'], 'additionalProperties': False}
    body = {'type': 'object', 'properties': {
        'candidates': {'type': 'array', 'items': cand, 'minItems': 1, 'maxItems': 6},
        'summary': {'type': 'string'},
        'callsigns': {'type': 'array', 'items': {'type': 'string'}},
        'evidence': {'type': 'array', 'items': {'type': 'string'}}},
        'required': ['candidates', 'summary', 'callsigns', 'evidence'], 'additionalProperties': False}
    return {'type': 'json_schema', 'json_schema': {'name': 'track_identity', 'strict': True, 'schema': body}}


def hms(t):
    t = int(t)
    return f'{t // 3600:02d}:{t % 3600 // 60:02d}:{t % 60:02d}'


def build_prompt(recorder: str, sheet: dict, stats: dict, lines: list) -> str:
    rows = '\n'.join(f'{c:2d}  {s["sheet"]:<26} pos {s["position"] or "-":<6} {s["role"]}'
                     for c, s in sorted(sheet.items()))
    total = max(1, stats['words'])
    head = (f'Recorder {recorder} track sheet (channel, sheet label, CCS position, what is heard):\n{rows}\n'
            f' 0  (none)                      -      no own speech: empty track, time code, or bleed only.\n\n'
            f'This track: {stats["words"]} transcribed words over the tape; {stats["own_words"] * 100 // total}% '
            f'heard only on this track, {stats["local_shared_words"] * 100 // total}% on 1-3 other tracks, '
            f'{stats["broadcast_words"] * 100 // total}% broadcast background (removed). Transcripts are automatic '
            f'and contain recognition errors.\n\nExcerpt (tape time, text):\n')
    body = []
    for t, text, shared in lines:
        tag = f'  {{also on {len(shared)} other tracks}}' if shared else ''
        body.append(f'[{hms(t)}] {text}{tag}')
    if not body:
        body.append('(no distinctive speech at all)')
    return GUIDE + '\n\n' + head + '\n'.join(body)


def prompt_version(model):
    return 'channelid-hgx-v1' if model == HGX_MODEL else PROMPT_VERSION


def prompt_key(prompt: str, model: str) -> str:
    return hashlib.sha256(f'{prompt_version(model)}|{model}|{SYSTEM}|{prompt}'.encode()).hexdigest()[:20]


def stream(prompt: str, *, on_delta=None, timeout=900, max_tokens=12000, system=SYSTEM, response_format=None,
           reasoning_effort='low', model=None):
    """Return (content, reasoning, meta). ``on_delta(kind, text)`` gets 'reasoning'/'content' tokens."""
    hgx = model == HGX_MODEL
    url, key, model = hgx_settings() if hgx else settings()
    payload = {'model': model, 'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': prompt}],
               'max_tokens': max_tokens, 'temperature': 0.1, 'stream': True, 'reasoning_effort': reasoning_effort,
               'response_format': response_format or schema(), 'stream_options': {'include_usage': True}}
    headers = {'Content-Type': 'application/json', 'Accept': 'text/event-stream'}
    if key:
        headers['Authorization'] = f'Bearer {key}'
    request = urllib.request.Request(url + '/chat/completions', data=json.dumps(payload).encode('utf-8'),
                                     headers=headers)
    content, reasoning, finish, usage = [], [], None, {}
    t0 = time.monotonic()
    open_stream = _open_hgx if hgx else urllib.request.urlopen
    with open_stream(request, timeout=timeout) as response:
        for line in response:
            line = line.decode('utf-8', 'replace').strip()
            if not line.startswith('data:'):
                continue
            data = line[5:].strip()
            if data == '[DONE]':
                break
            try:
                chunk = json.loads(data)
            except json.JSONDecodeError:
                continue
            if chunk.get('error'):
                raise BackendError(f'stream error: {chunk["error"]}')
            usage = chunk.get('usage') or usage
            for choice in chunk.get('choices') or []:
                finish = choice.get('finish_reason') or finish
                delta = choice.get('delta') or {}
                r = delta.get('reasoning') or delta.get('reasoning_content') or ''
                c = delta.get('content') or ''
                if r:
                    reasoning.append(r)
                    on_delta and on_delta('reasoning', r)
                if c:
                    content.append(c)
                    on_delta and on_delta('content', c)
    if hgx and not finish and not content:
        raise HGXUnavailable('HGX stream closed without an answer')
    meta = dict(backend='hgx' if hgx else 'strata', finish_reason=finish,
                elapsed_s=round(time.monotonic() - t0, 2), model=model, usage=usage)
    return ''.join(content), ''.join(reasoning), meta


def parse(content: str) -> dict:
    text = content.strip()
    if text.startswith('```'):
        text = text.strip('`').split('\n', 1)[-1]
    start, end = text.find('{'), text.rfind('}')
    data = json.loads(text[start:end + 1])
    cands = []
    for c in data.get('candidates') or []:
        ch, p = int(c['channel']), float(c['p'])
        if 0 <= ch <= 30 and p >= 0 and ch not in [x['channel'] for x in cands]:
            cands.append(dict(channel=ch, p=p))
    if not cands:
        raise ValueError('no candidates')
    total = sum(c['p'] for c in cands)
    if total > 1.0:
        for c in cands:
            c['p'] /= total
    return dict(candidates=cands, summary=str(data.get('summary', ''))[:600],
                callsigns=[str(x)[:40] for x in (data.get('callsigns') or [])][:12],
                evidence=[str(x)[:240] for x in (data.get('evidence') or [])][:6])


def assess(prompt: str, cache_path: Path, *, on_delta=None, retries=3, model=None):
    """Cached assessment. The cache file holds prompt, reasoning, answer and parse."""
    model = model or model_id()
    key = prompt_key(prompt, model)
    if cache_path.is_file():
        cached = json.loads(cache_path.read_text(encoding='utf-8'))
        if cached.get('key') == key and cached.get('parsed'):
            return cached, True
    last = None
    for attempt in range(retries):
        try:
            content, reasoning, meta = stream(prompt, on_delta=on_delta, model=model)
            if meta['model'] != model:
                raise BackendError('Model changed during assessment')
            if meta['finish_reason'] != 'stop':
                raise BackendError(f'finish_reason {meta["finish_reason"]}')
            parsed = parse(content)
            record = dict(key=key, prompt_version=prompt_version(model), model=model, meta=meta, attempt=attempt,
                          prompt=prompt, reasoning=reasoning, content=content, parsed=parsed)
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = cache_path.with_suffix('.tmp')
            tmp.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding='utf-8', newline='\n')
            tmp.replace(cache_path)
            return record, False
        except HGXUnavailable:
            raise
        except (BackendError, ValueError, KeyError, json.JSONDecodeError, urllib.error.URLError, OSError) as exc:
            last = exc
            on_delta and on_delta('error', f'\n[attempt {attempt + 1} failed: {exc}]\n')
            time.sleep(3 * (attempt + 1))
    raise BackendError(f'assessment failed after {retries} attempts: {last}')
