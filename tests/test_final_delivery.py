"""Combined 07c/08 audio, source binding and two-host resume behavior."""
from pathlib import Path
import csv
import hashlib
import json
import sys
import tempfile
import unittest

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import _bootstrap
import final_cleanup
import final_delivery
import final_channel_key
from speech_normalization import Settings


class FinalDeliveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.source = root / 'retimed' / 'A15_T123' / 'CH03' / 'retimed.wav'
        self.source.parent.mkdir(parents=True)
        self.out = root / 'final' / 'A15_T123' / 'CH03'
        t = np.arange(32 * 8000 + 13) / 8000
        self.wave = (.07 * np.sin(2 * np.pi * 58.7 * t)).astype('<f4')
        sf.write(self.source, self.wave, 8000, subtype='FLOAT')
        audio = dict(frames=len(t), sample_rate=8000, decoded_float32_sha256=hashlib.sha256(self.wave).hexdigest())
        (self.source.parent / 'retime.json').write_text(json.dumps(dict(status='complete', audio=audio)))
        (self.source.parent / 'transcript_times.tsv').write_bytes(b'elapsed\n0.125\n')
        self.options = dict(settings=Settings(), hum_db=6., presence_db=3., timing_only=False)

    def test_off_grid_hum_and_render_resume(self):
        name = 'A15_T123_CH05_CAPCOM_RT_origCH03.wav'
        options = dict(self.options, output_name=name)
        rec = final_delivery.finalize(self.source, self.out, **options)
        info = sf.info(self.out / name)
        self.assertEqual((info.frames, info.samplerate, info.subtype, info.channels), (len(self.wave), 8000, 'PCM_16', 1))
        y, _ = sf.read(self.out / name)
        window = slice(10 * 8000, 20 * 8000)
        cut = 20 * np.log10(np.linalg.norm(self.wave[window]) / np.linalg.norm(y[window]))
        self.assertTrue(5.5 < cut < 6.1, cut)
        self.assertEqual(rec['analysis']['gain_db'], 0.)
        self.assertEqual(rec['output']['file'], name)
        self.assertEqual(json.loads((self.out / 'normalization.json').read_bytes())['output']['file'], name)
        self.assertTrue(final_delivery.matching(self.out, self.source, options))
        self.assertEqual((self.out / 'transcript_times.tsv').read_bytes(), b'elapsed\n0.125\n')
        with self.assertRaisesRegex(ValueError, 'differs'):
            final_delivery.matching(self.out, self.source, dict(options, presence_db=1.))

    def test_timecode_from_measured_channel_keeps_waveform(self):
        (self.source.parents[1] / 'head_rows.json').write_text('{"timecode_channel":3}')
        rec = final_delivery.finalize(self.source, self.out, **self.options)
        self.assertEqual(rec['cleanup']['bypass'], 'timing_only')
        y, _ = sf.read(self.out / 'normalized.wav')
        np.testing.assert_allclose(self.wave, y, atol=1.51 / 32768)

    def test_mismatched_retime_digest_never_publishes(self):
        sf.write(self.source, self.wave * .5, 8000, subtype='FLOAT')
        with self.assertRaisesRegex(ValueError, '07b audio differs'):
            final_delivery.finalize(self.source, self.out, **self.options)
        self.assertFalse(self.out.exists())

    def test_dark_voiced_passage_gets_presence_but_quiet_and_single_carrier_do_not(self):
        t = np.arange(80000) / 8000
        tones = sum(np.sin(2 * np.pi * h * 137 * t) / (1 + h / 6) for h in range(2, 20))
        x = .01 * tones * ((t > 3) & (t < 7))
        y, active = final_cleanup.lift_speech(x, 3.)
        self.assertGreater(active, 50)
        self.assertGreater(np.linalg.norm(y - x), .01)
        self.assertTrue(np.all(y[:8000] == 0))
        _, active = final_cleanup.lift_speech(np.sin(2 * np.pi * 1000 * t), 3.)
        self.assertEqual(active, 0)


class ChannelKeyTests(unittest.TestCase):
    def test_indexes_published_folders_with_original_and_mapped_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tape = 'A15_T510075'
            final = root / 'final'
            channels = {}
            mapped_name = f'{tape}_CH15_CAPCOM_RT_origCH17.wav'
            for number, label, track in [(2, 'FD_OPS', None), (17, 'POS_EECOM', 15),
                                         (18, 'CSM_GNC', 14)]:
                if number != 18:
                    folder = final / tape / f'CH{number:02d}'
                    folder.mkdir(parents=True)
                    (folder / (mapped_name if number == 17 else 'normalized.wav')).touch()
                channels[str(number)] = dict(
                    delivered_label=label, true_channel=track,
                    true_label={15: 'CAPCOM_RT', 14: 'CAPCOM_LT'}.get(track), confidence='high', posterior=0.98,
                    source_filename=f'{tape}_HR1L_CH{number}_{label}_207-18-05-00_208-11-14-21.wav')
            record = dict(tape=tape, version='channelid-shared-v2', shared=dict(grouping='tape'),
                          head='HR1L', channels=channels)
            source = root / (tape + '.json')
            source.write_bytes(json.dumps(record).encode())
            self.assertEqual(final_channel_key.delivery_name(record, 'CH02'), f'{tape}_unmapped_origCH02.wav')
            key = final_channel_key.publish_key(final, root)
            expected = key.read_bytes()
            self.assertNotIn(b'\r', expected)
            with key.open(encoding='utf-8') as handle:
                unmapped, mapped = csv.DictReader(handle, delimiter='\t')
            self.assertEqual((unmapped['delivered_channel'], unmapped['mapped_track'], unmapped['mapped_channel_name']),
                             ('CH02', 'No track', ''))
            self.assertEqual((mapped['head'], mapped['original_filename_label'], mapped['mapped_track'],
                              mapped['mapped_channel_name'], mapped['final_wav']),
                             ('HR1L', 'POS_EECOM', 'CH15', 'CAPCOM_RT', f'{tape}/CH17/{mapped_name}'))
            del channels['17']
            source.write_bytes(json.dumps(record).encode())
            with self.assertRaisesRegex(ValueError, 'Missing stage-10 entry'):
                final_channel_key.publish_key(final, root)
            self.assertEqual(key.read_bytes(), expected)


if __name__ == '__main__':
    unittest.main()
