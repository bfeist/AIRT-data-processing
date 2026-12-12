"""Search and play the final Apollo 15 transcripts. Run with uv run python scripts/transcript_search/server.py."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import re
import sqlite3
import threading
import time
import wave
from contextlib import closing
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit


HERE = Path(__file__).resolve().parent
DEFAULT_ROOT = Path('F:/Apollo_15_30-Track/final')
DEFAULT_DB = HERE.parents[1] / '.local/transcript_search/index.sqlite3'
RANGE_ZERO = datetime(1971, 7, 26, 13, 34, tzinfo=timezone.utc)
PAGE_SIZE = 500
BIN_HOURS = 6
CONTEXT_SECONDS = 15


def inventory(root):
    key = (root / 'tape_channel_key.tsv').read_bytes()
    with io.StringIO(key.decode('utf-8-sig'), newline='') as handle:
        channels = {Path(row['final_wav']).parent.as_posix(): row
                    for row in csv.DictReader(handle, delimiter='\t')}
    digest = hashlib.sha256(b'transcript-search-v1\0' + str(root).encode() + b'\0' + key)
    sources = []
    for tsv in sorted(root.glob('A15_T*/CH[0-9][0-9]/timed_transcript.tsv')):
        channel = channels.get(tsv.parent.relative_to(root).as_posix(), {})
        wav = published_wav(tsv.with_name(Path(channel.get('final_wav', 'normalized.wav')).name))
        if not wav.is_file():
            raise ValueError(f'Missing final audio for {tsv}')
        relative = wav.relative_to(root).as_posix()
        stat = tsv.stat()
        digest.update(f'{relative}\0{stat.st_size}:{stat.st_mtime_ns}\n'.encode())
        sources.append((tsv, relative, channel))
    if not sources:
        raise ValueError(f'No final timed transcripts in {root}')
    return digest.hexdigest(), sources


def published_wav(path):
    if path.name == 'normalized.wav' and not path.is_file():
        names = list(path.parent.glob(f'*_orig{path.parent.name}.wav'))
        if len(names) == 1:
            return names[0]
    return path


def segments(tsv):
    # The stage-07b writer emits literal TSV. Quotes in the text are speech punctuation.
    # Skip the much more numerous word rows before decoding or converting fields.
    with tsv.open('rb') as handle:
        header = handle.readline().decode().rstrip('\r\n').split('\t')
        if header[0] != 'kind':
            raise ValueError(f'Unexpected transcript header in {tsv}')
        text, start, end, get = map(header.index, ('text', 'start_s', 'end_s', 'get_start_s'))
        for line in handle:
            if line.startswith(b'segment\t'):
                cells = line.decode().rstrip('\r\n').split('\t')
                if cells[text].strip() and cells[start] and cells[end]:
                    a, b = float(cells[start]), float(cells[end])
                    if 0 <= a < b and math.isfinite(b):
                        yield cells[text], a, b, float(cells[get]) if cells[get] else None


def connect(db):
    con = sqlite3.connect(db.as_uri() + '?mode=ro', uri=True)
    con.row_factory = sqlite3.Row
    return con


def index_mission_time(con):
    """Order search postings by GET while keeping published clip IDs stable."""
    con.execute('BEGIN')
    con.execute('CREATE TABLE chronology(position INTEGER PRIMARY KEY, clip_id INTEGER, recording INTEGER)')
    con.execute("""INSERT INTO chronology(clip_id, recording)
        SELECT c.id, r.rowid FROM recordings r CROSS JOIN clips c
        WHERE c.id BETWEEN r.first_id AND r.last_id ORDER BY c.get NULLS LAST, c.id""")
    con.execute("""CREATE TABLE get_bins AS SELECT CAST(floor(c.get / ?) AS INTEGER) AS bucket,
        min(m.position) AS first, max(m.position) AS last
        FROM chronology m JOIN clips c ON c.id=m.clip_id GROUP BY bucket""", (BIN_HOURS * 3600,))
    # Hex encodes each exact filter value as a single FTS token, including names with punctuation.
    con.execute("""CREATE VIEW search_entries AS SELECT m.position AS id, c.text, hex(r.tape) AS tape,
        hex(coalesce(nullif(r.name,''),r.track)) AS channel
        FROM chronology m JOIN clips c ON c.id=m.clip_id JOIN recordings r ON r.rowid=m.recording""")
    con.execute('DROP TABLE IF EXISTS words')
    con.execute("""CREATE VIRTUAL TABLE words USING fts5(text,tape,channel,
        content='search_entries',content_rowid='id')""")
    con.execute("INSERT INTO words(words) VALUES ('rebuild')")
    con.execute('PRAGMA user_version=2')
    con.commit()


def prepare_index(root, db):
    fingerprint, sources = inventory(root)
    if db.is_file():
        with closing(sqlite3.connect(db)) as con:
            if con.execute('SELECT fingerprint FROM archive').fetchone()[0] == fingerprint:
                if con.execute('PRAGMA user_version').fetchone()[0] < 2:
                    print('Indexing existing clips by mission time', flush=True)
                    index_mission_time(con)
                return
    db.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=db.parent) as tmp:
        pending = Path(tmp) / 'index.sqlite3'
        with closing(sqlite3.connect(pending)) as con:
            con.executescript("""
                CREATE TABLE archive(fingerprint TEXT);
                CREATE TABLE recordings(tape TEXT, delivered TEXT, track TEXT, name TEXT,
                                        wav TEXT, first_id INTEGER, last_id INTEGER);
                CREATE TABLE clips(id INTEGER PRIMARY KEY, text TEXT, start REAL, end REAL, get REAL);
            """)
            last = 0
            for i, (tsv, wav, key) in enumerate(sources, 1):
                inserted = con.executemany('INSERT INTO clips(text,start,end,get) VALUES (?,?,?,?)',
                                           segments(tsv)).rowcount
                con.execute('INSERT INTO recordings VALUES (?,?,?,?,?,?,?)',
                            (tsv.parents[1].name, tsv.parent.name, key.get('mapped_track', 'Unmapped'),
                             key.get('mapped_channel_name', ''), wav, last + 1, last + inserted))
                last += inserted
                if i % 100 == 0:
                    print(f'Indexed {i}/{len(sources)} transcripts', flush=True)
            print(f'Building full-text index for {last:,} clips', flush=True)
            con.execute('INSERT INTO archive VALUES (?)', (fingerprint,))
            con.commit()
            index_mission_time(con)
        pending.replace(db)


def archive_info(con):
    info = con.execute('SELECT count(*) AS files, max(last_id) AS clips FROM recordings').fetchone()
    return dict(info) | {'context_seconds': CONTEXT_SECONDS,
        'tapes': [r[0] for r in con.execute('SELECT DISTINCT tape FROM recordings ORDER BY tape')],
        'channels': [r[0] for r in con.execute("""
            SELECT DISTINCT CASE WHEN name='' THEN track ELSE name END AS channel
            FROM recordings ORDER BY channel""")]}


def clip_result(record, highlighted=None):
    row = dict(record)
    # A rebuild can renumber SQLite rows. Bind shared links to the delivered audio
    # interval, and distinguish transcripts that share the same frame boundaries.
    digest = hashlib.sha256(row['text'].encode()).hexdigest()[:16]
    row['share_key'] = f"{row['tape']}/{row['delivered']}/{row['start']}/{row['end']}/{digest}"
    if highlighted is not None:
        row['text'] = highlighted
    row['utc'] = None
    if row['get'] is not None:
        ms = math.copysign(math.floor(abs(row['get']) * 1000 + 0.5), row['get'])
        row['utc'] = (RANGE_ZERO + timedelta(milliseconds=ms)).isoformat(timespec='milliseconds')
    return row


def shared_clip(con, key):
    parts = key.split('/')
    if len(parts) != 5:
        raise LookupError('Invalid clip link')
    tape, channel, start, end, _ = parts
    rows = con.execute("""SELECT c.*,r.tape,r.delivered,r.track,r.name
        FROM recordings r CROSS JOIN clips c WHERE r.tape=? AND r.delivered=?
        AND c.id BETWEEN r.first_id AND r.last_id AND c.start=? AND c.end=?""",
                       (tape, channel, start, end))
    for row in rows:
        hit = clip_result(row)
        if hit['share_key'] == key:
            return hit
    raise LookupError('Clip not found in this archive')


def search(con, query, tape='', channel='', page=1, bucket='all'):
    # Treat unquoted words as AND terms and quoted runs as literal phrases.
    parts = re.findall(r'"([^"]+)"|([^"\s]+)', query)
    terms = [a or b for a, b in parts if re.search(r'[^\W_]', a or b)]
    clauses = ['text : "' + term.replace('"', '""') + '"' for term in terms]
    for field, value in [('tape', tape), ('channel', channel)]:
        if value:
            clauses.append(f'{field} : "{value.encode().hex()}"')
    expr = ' AND '.join(clauses)
    bins, ranges = [], []
    for span in con.execute('SELECT * FROM get_bins ORDER BY first'):
        key = 'unplaced' if span['bucket'] is None else str(span['bucket'])
        low, high = span['first'], span['last']
        if query.strip() and not terms:
            count = 0
        elif expr:
            count = con.execute('SELECT count(*) FROM words WHERE words MATCH ? AND rowid BETWEEN ? AND ?',
                                (expr, low, high)).fetchone()[0]
        else:
            count = high - low + 1
        bins.append(dict(key=key, count=count))
        if bucket in ('all', key) and count:
            ranges.append((low, high, count))
    total = sum(count for _, _, count in ranges)
    pages = (total + PAGE_SIZE - 1) // PAGE_SIZE
    page = max(1, min(page, pages))
    offset = (page - 1) * PAGE_SIZE
    hits = []
    for low, high, count in ranges:
        if offset >= count:
            offset -= count
            continue
        limit = PAGE_SIZE - len(hits)
        if expr:
            matches = con.execute("""SELECT rowid, highlight(words,0,char(2),char(3)) FROM words
                WHERE words MATCH ? AND rowid BETWEEN ? AND ? ORDER BY rowid LIMIT ? OFFSET ?""",
                                  (expr, low, high, limit, offset))
        else:
            matches = ((position, None) for position in range(low + offset, min(high+1, low+offset+limit)))
        for position, highlighted in matches:
            row = con.execute("""SELECT c.*,r.tape,r.delivered,r.track,r.name FROM chronology m
                JOIN clips c ON c.id=m.clip_id JOIN recordings r ON r.rowid=m.recording
                WHERE m.position=?""", (position,)).fetchone()
            hits.append(clip_result(row, highlighted))
        offset = 0
        if len(hits) == PAGE_SIZE:
            break
    return dict(hits=hits, page=page, pages=pages, page_size=PAGE_SIZE, total=total,
                bins=bins, bin_hours=BIN_HOURS)


def clip_audio(root, con, clip_id, context=False):
    row = con.execute("""SELECT wav,start,end FROM clips JOIN recordings
        ON clips.id BETWEEN first_id AND last_id WHERE clips.id=?""", (clip_id,)).fetchone()
    if row is None:
        raise LookupError('Unknown clip')
    with wave.open(str(published_wav(root / row['wav'])), 'rb') as source:
        rate = source.getframerate()
        first = max(0, round(row['start'] * rate))
        stop = min(source.getnframes(), round(row['end'] * rate))
        if stop <= first:
            raise ValueError('Clip falls outside its final WAV')
        if context:
            first = max(0, first - rate * CONTEXT_SECONDS)
            stop = min(source.getnframes(), stop + rate * CONTEXT_SECONDS)
        source.setpos(first)
        data = io.BytesIO()
        with wave.open(data, 'wb') as out:
            out.setparams(source.getparams()._replace(nframes=stop - first))
            out.writeframes(source.readframes(stop - first))
        return data.getvalue()


class ArchiveServer(ThreadingHTTPServer):
    def __init__(self, address, handler):
        self.workers = threading.BoundedSemaphore(32)
        self.reject_lock = threading.Lock()
        self.next_reject_log = 0.0
        self.suppressed = 0
        super().__init__(address, handler)

    def process_request(self, request, client_address):
        if not self.workers.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.workers.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.workers.release()

    def log_unknown(self, handler, path):
        with self.reject_lock:
            now = time.monotonic()
            if now < self.next_reject_log:
                self.suppressed += 1
                return
            handler.log_message('404 unknown route %r (%d other rejections since last sample)',
                                path[:160], self.suppressed)
            self.next_reject_log = now + 60
            self.suppressed = 0


class Handler(BaseHTTPRequestHandler):
    timeout = 10  # Idle socket read/write timeout.

    def do_GET(self):
        try:
            if len(self.path) > 4096:
                self.send_error(414)
                return
            url = urlsplit(self.path)
            audio = re.fullmatch(r'/clips/([0-9]{1,16})\.wav', url.path)
            if url.netloc or url.scheme or (not audio and url.path not in ('/', '/api/archive', '/api/clip', '/api/search')):
                self.server.log_unknown(self, url.path)
                self.send_response_only(404)
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
            if url.path == '/':
                data, mime = (HERE / 'index.html').read_bytes(), 'text/html; charset=utf-8'
            else:
                with closing(connect(self.server.db)) as con:
                    if url.path == '/api/archive':
                        data = json.dumps(archive_info(con)).encode()
                    elif url.path == '/api/clip':
                        key = parse_qs(url.query, max_num_fields=1).get('clip', [''])[0]
                        data = json.dumps(shared_clip(con, key)).encode()
                    elif url.path == '/api/search':
                        args = parse_qs(url.query, max_num_fields=10)
                        query, tape, channel, page, bucket = [
                            args.get(k, [''])[0] for k in ('q', 'tape', 'channel', 'page', 'bucket')]
                        if len(query) > 300:
                            raise ValueError('Use a search of 300 characters or fewer')
                        data = json.dumps(search(con, query, tape, channel, int(page or 1), bucket or 'all')).encode()
                    else:
                        context = parse_qs(url.query).get('context') == ['1']
                        data = clip_audio(self.server.root, con, int(audio[1]), context)
                mime = 'audio/wav' if url.path.startswith('/clips/') else 'application/json'
            self.send_response(200)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except (ValueError, OverflowError):
            self.send_error(400)
        except (LookupError, FileNotFoundError):
            self.send_error(404)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--final-root', type=Path, default=DEFAULT_ROOT)
    parser.add_argument('--db', type=Path, default=DEFAULT_DB)
    parser.add_argument('--host', default='0.0.0.0', help='IPv4 address to listen on (default: all interfaces)')
    parser.add_argument('--port', type=int, default=8770)
    args = parser.parse_args()
    root, db = args.final_root.resolve(), args.db.resolve()
    with ArchiveServer((args.host, args.port), Handler) as server:
        prepare_index(root, db)
        server.root, server.db = root, db
        print(f'Listening on {server.server_address[0]}:{server.server_port}', flush=True)
        server.serve_forever()


if __name__ == '__main__':
    main()
