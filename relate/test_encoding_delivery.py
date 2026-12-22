"""Issue #76: native candidate and byte-identical offline download fixtures."""
import base64
from contextlib import redirect_stdout
import io
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import quote

import graph as g
import reader
import release


OP = 'a' * 64
BLOCKED = 'file://'
QUOTE = '“Entity’s obligations” – Art. 3(1); Geltung für Behörden.'
ERROR = '^unsafe delivery content$'


def b64(text):
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip('=')


def source_graph(text, *, place='document'):
    doc = {'metadata': {'quotes': [{'text': text if place == 'document' else QUOTE}]}}
    if place == 'key':
        doc['metadata'][text] = QUOTE
    prefix, suffix = '# Test\n\n```json\n', '```\n'
    if place == 'prefix':
        prefix = text + '\n' + prefix
    if place == 'suffix':
        suffix += text
    desc = g.source('fixture.md', doc, prefix, suffix)
    graph = g.Graph()
    g.decompose(graph, desc, doc, {}, 0)
    if place == 'node':
        graph.put('Rationale', 'test-rationale', text=text)
    if place == 'edge':
        graph.edges[0][-1]['note'] = text
    return graph, g.seal(graph, OP, None, {}), desc, doc


def binding(raw, fp):
    return dict(operation_id=OP, predecessor=None, logical_sha256=fp, sha256=g.sha(raw), size=len(raw))


class EncodingScreen(unittest.TestCase):
    def test_native_bytes_keep_the_existing_narrow_locator_policy(self):
        screen = release._delivery_screen(())
        # Arbitrary native bytes can look like Base64 of a relative path. The
        # legacy wide tilde check belongs to decoded graph text, not the file.
        screen(b'\x00' + b64('~/x').encode() + b'\x00', binary=True)
        with self.assertRaisesRegex(ValueError, ERROR):
            screen(b64('~/x'))
        with self.assertRaisesRegex(ValueError, ERROR):
            screen(b'\x00' + b64('~/.env').encode() + b'\x00', binary=True)

    def test_short_and_multiword_forms_have_text_byte_and_nested_parity(self):
        short = 'Q~'
        protected = 'Magenta Alpine Registry'
        unicode = '⛿🔏'
        screen = release._delivery_screen([short, protected, unicode])
        rows = [
            (False, short),
            (False, b64(short)),
            (False, base64.b64encode(unicode.encode()).decode()),
            (False, b64(unicode)),
            (False, r'\u26ff\ud83d\udd0f'),
            (False, r'\U000026ff\U0001f50f'),
            (False, '%2551%257E'),
            (False, '&#x51;&#126;'),
            (False, r'\x51\u007e'),
            (False, 'Ｑ～'),
            (False, 'Magenta\tAlpine\u00a0  Registry'),
            (False, 'Magenta&emsp;Alpine&#10;Registry'),
            (False, r'Magenta\tAlpine\nRegistry'),
            (False, b64(quote('Magenta\nAlpine\tRegistry', safe=''))),
            (False, b64(b64(short))),
            (False, b64('file://')),
            (False, '%66ile&#58;\\u002f%2F'),
            (False, b64('-----BEGIN\tFIXTURE\nPRIVATE  KEY-----')),
            (True, '“public key” (see Article 12); AAAA'),
            (True, 'Magenta and Alpine Registry'),
            (True, 'Magenta Alpine Registers'),
            (True, 'Article 51 — "Alpine Registry"'),
            (True, 'Literal ' + b64('UI') + ' or ' + b64('Magenta Alpine Registers')),
            (True, QUOTE),
            (True, 'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX%3A32024R2847'),
        ]
        for allowed, value in rows:
            for surface, wrapped in (('text', value), ('bytes', value.encode()),
                                      ('nested value', {'outer': [({'inner': value},)]}),
                                      ('nested key', {'outer': [{value: 'quotation'}]})):
                with self.subTest(value=value, surface=surface, allowed=allowed):
                    if allowed:
                        screen(wrapped)
                    else:
                        with self.assertRaisesRegex(ValueError, ERROR):
                            screen(wrapped)

    def test_individually_encoded_phrase_components_across_surfaces(self):
        screen = release._delivery_screen(['ALPHA OMEGA'])
        alpha = base64.b64encode(b'ALPHA').decode()
        omega = base64.b64encode(b'OMEGA').decode()
        for allowed, value in (
            (False, 'ALPHA OMEGA'),
            (False, b64('ALPHA OMEGA')),
            (False, f'{alpha} {omega}'),
            (False, f'{alpha}\tOMEGA'),
            (False, f'ALPHA&emsp;{b64("OMEGA")}'),
            (False, f'%41LPHA&#10;{omega}'),
            (True, f'{alpha} {b64("OMIKRON")}'),
            (True, f'{alpha}, {omega}'),
            (True, f'{alpha} and {omega}'),
            (True, f'X{alpha} {omega}'),
        ):
            for surface, wrapped in (('text', value), ('bytes', value.encode()),
                                     ('binary', b'\x00' + value.encode() + b'\x00'),
                                     ('nested', {'outer': [value]})):
                with self.subTest(value=value, surface=surface, allowed=allowed):
                    if allowed:
                        screen(wrapped, binary=surface == 'binary')
                    else:
                        with self.assertRaisesRegex(ValueError, ERROR):
                            screen(wrapped, binary=surface == 'binary')
        screen({'first': alpha, 'second': omega})  # no assembly across fields


class EncodingDelivery(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def download_offline(self, candidate, meta, directory):
        raw = candidate.read_bytes()
        response = io.BytesIO(raw)
        response.status = 200
        response.getheader = {'Content-Length': str(len(raw))}.get
        # Stub only HTTP; reader.download validates and stores the real native bytes.
        with patch('http.client.HTTPSConnection') as https:
            https.return_value.getresponse.return_value = response
            return reader.download(dict(meta, release_id=11, asset_id=12), self.root / directory)

    def test_candidate_rejects_short_unpadded_base64(self):
        graph, fp, _, _ = source_graph(b64(BLOCKED))
        out = self.root / 'candidate'
        with redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, ERROR):
            release.assemble(graph, out, OP, None, OP, 'd' * 40, fp)
        self.assertFalse((out / 'candidate.json').exists())

    def test_candidate_rejects_encoded_literals_in_every_graph_placement(self):
        for place in ('document', 'key', 'node', 'edge', 'prefix', 'suffix'):
            with self.subTest(place=place):
                graph, fp, _, _ = source_graph(b64(BLOCKED), place=place)
                out = self.root / place
                with redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, ERROR):
                    release.assemble(graph, out, OP, None, OP, 'd' * 40, fp)
                self.assertFalse((out / 'candidate.json').exists())
                downloaded = self.root / f'{place}.rl'
                shutil.copyfile(out / release.NAMES[0], downloaded)
                with self.assertRaisesRegex(ValueError, ERROR):
                    release.check_delivery(downloaded, fp, binding(downloaded.read_bytes(), fp))

    def test_reopened_candidate_and_download_keep_original_quote(self):
        text = f'{QUOTE} Literal examples: {b64("UI")} and %E2%80%93. '
        text += 'Source: https://data.europa.eu/eli/reg/2024/2847/oj'
        graph, fp, desc, doc = source_graph(text)
        out = self.root / 'candidate'
        with redirect_stdout(io.StringIO()):
            meta = release.assemble(graph, out, OP, None, OP, 'd' * 40, fp)
        candidate = out / meta['name']
        downloaded = self.download_offline(candidate, meta, 'download')
        candidate_bytes = candidate.read_bytes()
        receipts = [release.check_delivery(path, fp, meta) for path in (candidate, downloaded)]
        self.assertEqual(receipts[0], receipts[1])
        for path in (candidate, downloaded):
            self.assertEqual(path.read_bytes(), candidate_bytes)
            restored, material = g.recover(path)
            self.assertEqual(g.raw(restored[0], material[0]), g.raw(desc, doc))
        g.export(downloaded, self.root / 'export')
        self.assertEqual((self.root / 'export' / 'fixture.json').read_bytes(), g.payload(doc).encode())

    def test_native_locator_like_incidental_bytes_do_not_veto_delivery(self):
        graph, fp, _, _ = source_graph(QUOTE)
        candidate = self.root / 'candidate.rl'
        g.save(graph, candidate)
        raw = candidate.read_bytes() + b'\x00~/x\x00' + b64('~/x').encode() + b'\x00'
        candidate.write_bytes(raw)
        receipt = release.check_delivery(candidate, fp, binding(raw, fp))
        self.assertEqual(receipt['logical_sha256'], fp)
        self.assertEqual(candidate.read_bytes(), raw)

    def test_download_rejects_encoded_bytes_with_honest_inventory(self):
        graph, fp, _, _ = source_graph(QUOTE)
        candidate = self.root / 'candidate.rl'
        g.save(graph, candidate)
        original = candidate.read_bytes()
        downloaded = self.root / 'download.rl'
        raw = original + b'\x00' + b64(BLOCKED).encode() + b'\x00'
        downloaded.write_bytes(raw)
        release.check_delivery(candidate, fp, binding(original, fp))
        with self.assertRaisesRegex(ValueError, ERROR):
            release.check_delivery(downloaded, fp, binding(raw, fp))

    def test_multiword_phrase_is_rechecked_after_download(self):
        protected = ['Magenta Alpine Registry']
        for allowed, value in ((False, b64('Magenta\tAlpine\nRegistry')),
                               (True, b64('Magenta\tAlpine\nRegistries'))):
            with self.subTest(allowed=allowed):
                graph, fp, _, _ = source_graph(value, place='edge')
                out = self.root / str(allowed)
                with redirect_stdout(io.StringIO()):
                    # A private per-delivery inventory is deliberately not in the public build.
                    meta = release.assemble(graph, out, OP, None, OP, 'd' * 40, fp)
                candidate = out / meta['name']
                download = self.download_offline(candidate, meta, f'copy-{allowed}')
                for path in (candidate, download):
                    if allowed:
                        release.check_delivery(path, fp, meta, protected=protected)
                    else:
                        with self.assertRaisesRegex(ValueError, ERROR):
                            release.check_delivery(path, fp, meta, protected=protected)

    def test_individually_encoded_phrase_is_rejected_in_candidate_and_download(self):
        protected = ['ALPHA OMEGA']
        for place in ('document', 'prefix'):
            for kind, allowed, value in (
                ('split', False, ' '.join(base64.b64encode(word).decode() for word in (b'ALPHA', b'OMEGA'))),
                ('mixed', False, f'%41LPHA&emsp;{b64("OMEGA")}'),
                ('nearby', True, f'{b64("ALPHA")} {b64("OMIKRON")}'),
            ):
                with self.subTest(place=place, kind=kind):
                    graph, fp, desc, doc = source_graph(value, place=place)
                    out = self.root / f'{place}-{kind}'
                    with redirect_stdout(io.StringIO()):
                        meta = release.assemble(graph, out, OP, None, OP, 'd' * 40, fp)
                    candidate = out / meta['name']
                    raw = candidate.read_bytes()
                    download = self.download_offline(candidate, meta, f'{place}-{kind}-copy')
                    self.assertEqual(download.read_bytes(), raw)
                    for path in (candidate, download):
                        with self.subTest(path=path.name):
                            if allowed:
                                release.check_delivery(path, fp, meta, protected=protected)
                                restored, material = g.recover(path)
                                self.assertEqual(g.raw(restored[0], material[0]), g.raw(desc, doc))
                            else:
                                with self.assertRaisesRegex(ValueError, ERROR):
                                    release.check_delivery(path, fp, meta, protected=protected)

    def test_recovered_document_has_its_own_screen(self):
        graph, fp, _, _ = source_graph(QUOTE)
        candidate = self.root / 'candidate.rl'
        g.save(graph, candidate)
        download = self.root / 'copy.rl'
        shutil.copyfile(candidate, download)
        meta = binding(candidate.read_bytes(), fp)
        recover, export = g.recover, g.export

        def recovered(path):
            descs, docs = recover(path)
            docs[0]['metadata']['quotes'][0]['text'] = b64(BLOCKED)
            return descs, docs

        def clean_export(path, out):
            # Keep the exported bytes clean to isolate only the recovery path.
            with patch.object(g, 'recover', recover):
                export(path, out)

        for path in (candidate, download):
            with self.subTest(path=path.name):
                release.check_delivery(path, fp, meta)
                with patch.object(g, 'recover', recovered), patch.object(g, 'export', clean_export):
                    with self.assertRaisesRegex(ValueError, ERROR):
                        release.check_delivery(path, fp, meta)

    def test_export_only_text_and_ledger_are_screened_on_both_files(self):
        graph, fp, _, _ = source_graph(QUOTE)
        candidate = self.root / 'candidate.rl'
        g.save(graph, candidate)
        download = self.root / 'copy.rl'
        shutil.copyfile(candidate, download)
        meta = binding(candidate.read_bytes(), fp)
        export = g.export
        for name in ('fixture.json', 'assertions.jsonl', 'extra.json'):
            for path in (candidate, download):
                for allowed, value in ((False, b64(BLOCKED)), (True, b64('Art. 12'))):
                    with self.subTest(file=name, path=path.name, allowed=allowed):
                        def changed_export(db, out):
                            export(db, out)
                            (out / name).write_bytes((g.enc({'quote': value}) + '\n').encode())

                        with patch.object(g, 'export', changed_export):
                            if allowed:
                                release.check_delivery(path, fp, meta)
                            else:
                                with self.assertRaisesRegex(ValueError, ERROR):
                                    release.check_delivery(path, fp, meta)

    def test_export_serialization_is_screened_as_well_as_parsed_values(self):
        graph, fp, _, _ = source_graph(QUOTE)
        candidate = self.root / 'candidate.rl'
        g.save(graph, candidate)
        meta = binding(candidate.read_bytes(), fp)
        export = g.export

        def changed_export(path, out):
            export(path, out)
            (out / 'extra.json').write_bytes(b'{"fixture" : [ 745 ]}\n')

        # This literal exists only in the serialized export, not in any parsed field.
        with patch.object(g, 'export', changed_export), self.assertRaisesRegex(ValueError, ERROR):
            release.check_delivery(candidate, fp, meta, protected=[': [ 745 ]'])
