"""Check the channel and clock joins against the samples served for a search hit."""
from contextlib import closing
from io import BytesIO
from http.client import HTTPConnection
from pathlib import Path
import sys
from threading import Thread
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from transcript_search import server


def test_unknown_routes_never_open_archive(capsys):
    # This listener has no DB configured. Valid traffic from the same proxy still works.
    with server.ArchiveServer(('127.0.0.1', 0), server.Handler) as app:
        thread = Thread(target=app.serve_forever, daemon=True)
        thread.start()
        try:
            for path, status in [('/absent-one', 404), ('/absent-two', 404), ('/?clip=example', 200)]:
                with closing(HTTPConnection(*app.server_address, timeout=3)) as client:
                    client.request('GET', path)
                    response = client.getresponse()
                    assert response.status == status
                    if status == 404:
                        assert response.read() == b''
        finally:
            app.shutdown()
            thread.join()
    assert capsys.readouterr().err.count('404 unknown route') == 1


def test_final_channel_clip_and_clocks(tmp_path):
    folder = tmp_path / 'A15_T510075/CH17'
    folder.mkdir(parents=True)
    wav = folder / 'normalized.wav'
    pcm = bytes(range(200))
    with wave.open(str(wav), 'wb') as out:
        out.setparams((1, 2, 100, 100, 'NONE', 'not compressed'))
        out.writeframes(pcm)
    key = tmp_path / 'tape_channel_key.tsv'
    key.write_bytes(b'final_wav\tmapped_track\tmapped_channel_name\n'
                    b'A15_T510075/CH17/normalized.wav\tCH15\tCAPCOM_RT\n')
    (folder / 'timed_transcript.tsv').write_bytes(
        b'kind\ttext\tstart_s\tend_s\tget_start_s\tsource_start_s\ttape_start_s\n'
        b'segment\t"Hello, Houston!"\t0.2\t0.8\t-0.0126\t10.3\t25.7\n'
        b'word\tHouston\t0.4\t0.6\t0.1874\t10.5\t25.9\n'
        b'segment\tHouston again.\t0.8\t1.0\t\t10.9\t26.3\n')
    db = tmp_path / 'search.db'
    server.prepare_index(tmp_path, db)
    with closing(server.connect(db)) as con:
        hits = server.search(con, '"hello houston"', 'A15_T510075', 'CAPCOM_RT')['hits']
        assert len(hits) == 1
        hit = hits[0]
        shared = server.shared_clip(con, hit['share_key'])
        assert shared['id'] == hit['id'] and shared['text'] == '"Hello, Houston!"'
        assert (hit['delivered'], hit['track'], hit['name']) == ('CH17', 'CH15', 'CAPCOM_RT')
        assert (hit['start'], hit['get'], hit['utc']) == (0.2, -0.0126, '1971-07-26T13:33:59.987+00:00')
        with wave.open(BytesIO(server.clip_audio(tmp_path, con, hit['id']))) as clip:
            assert clip.getnframes() == 60
            assert clip.readframes(60) == pcm[40:160]
        with wave.open(BytesIO(server.clip_audio(tmp_path, con, hit['id'], context=True))) as clip:
            assert clip.readframes(100) == pcm
        remaining = server.search(con, 'Houston', bucket='unplaced')['hits']
        assert len(remaining) == 1
        assert remaining[0]['utc'] is None and remaining[0]['get'] is None

    key.write_bytes(key.read_bytes().replace(b'CH15\tCAPCOM_RT', b'No track\t'))
    # An earlier recording moves all the old global IDs on rebuild.
    earlier = tmp_path / 'A15_T510074/CH17'
    earlier.mkdir(parents=True)
    for name in ('normalized.wav', 'timed_transcript.tsv'):
        (earlier / name).write_bytes((folder / name).read_bytes())
    server.prepare_index(tmp_path, db)
    with closing(server.connect(db)) as con:
        rebuilt = server.shared_clip(con, hit['share_key'])
        assert rebuilt['id'] != hit['id'] and rebuilt['tape'] == hit['tape']
        assert rebuilt['text'] == shared['text'] and rebuilt['track'] == 'No track'
        assert not server.search(con, 'Houston', channel='CAPCOM_RT')['hits']
        assert len(server.search(con, 'Houston', channel='No track')['hits']) == 2


def test_get_timeline_and_page_boundaries(tmp_path):
    import sqlite3

    with closing(sqlite3.connect(':memory:')) as con:
        con.row_factory = sqlite3.Row
        con.executescript("""
            CREATE TABLE recordings(tape, delivered, track, name, first_id, last_id);
            INSERT INTO recordings VALUES ('TA','CH17','CH15','CAPCOM_RT',1,506),
                                          ('TB','CH02','No track','',507,1012);
            CREATE TABLE clips(id INTEGER PRIMARY KEY, text, start, end, get REAL);
        """)
        gets = [None,-0.1,21600] + list(reversed(range(503)))
        con.executemany("INSERT INTO clips(text,start,end,get) VALUES ('Hello', 0, 1, ?)",
                        [(get,) for get in gets * 2])
        con.commit()
        server.index_mission_time(con)
        first = server.search(con, 'Hello')
        second = server.search(con, 'Hello', page=2)
        last = server.search(con, 'Hello', page=200)
        assert first['total'] == 1012 and last['page'] == last['pages'] == 3
        assert [len(data['hits']) for data in (first, second, last)] == [500, 500, 12]
        assert first['bins'] == [dict(key=k, count=n) for k,n in
                                 [('-1',2), ('0',1006), ('1',2), ('unplaced',2)]]
        actual = [hit['id'] for data in [first, second, last] for hit in data['hits']]
        assert actual == [r[0] for r in con.execute('SELECT id FROM clips ORDER BY get NULLS LAST,id')]
        scoped = server.search(con, 'Hello', tape='TA', channel='CAPCOM_RT', bucket='0', page=2)
        assert scoped['total'] == 503 and sum(b['count'] for b in scoped['bins']) == 506
        assert [h['get'] for h in scoped['hits']] == [500,501,502]
        assert server.search(con, '', page=2)['hits'][0]['id'] == second['hits'][0]['id']
