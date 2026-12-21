import json
from pathlib import Path
import unittest
import publish, reader, release

ROOT = Path(__file__).resolve().parents[1]
NAME = 'eu-law-graph.rl'

class FileContract(unittest.TestCase):
    def test_writer_name(self):
        self.assertEqual(list(publish.ASSETS), [NAME, 'qa.json', 'changes.md'])
        self.assertEqual(release.NAMES, list(publish.ASSETS))

    def test_reader(self):
        current = json.loads((ROOT/'current.json').read_bytes())
        self.assertEqual(reader._manifest(current), current)
        asset = current['assets'][current['name']]
        items = {NAME: asset, 'qa.json': current['assets']['qa.json'], 'changes.md': current['assets']['changes.md']}
        m = dict(current, release_id=42, asset_id=43, repo=publish.REPO, name=NAME, assets=items)
        self.assertEqual(reader._manifest(m), m)
        for change in (dict(name='akn4eu.rl'), dict(name='../'+NAME), dict(assets={**items, 'akn4eu.rl':asset}),
                       dict(assets={**items, NAME:dict(asset,size=0)}),dict(assets={}), dict(repo='another/repo')):
            with self.subTest(change=change), self.assertRaises(ValueError):
                reader._manifest(dict(m, **change))

    def test_edition_bound_to_source(self):
        path = ROOT/'current.json'
        if publish.sha(path.read_bytes()) != '71c9079e91d7be31a7952f1218eb56a732070b3c07a627771b4648fe6b10dc55':
            with self.assertRaises(ValueError): publish.compact_source(path)
            return
        source = publish.compact_source(path)
        new = {k:v for k,v in source.items() if k not in ('release_id','asset_id','reviews')}
        assets = new['assets'].copy()
        assets[NAME] = assets.pop('akn4eu.rl')
        new.update(name=NAME,repo=publish.REPO,assets=assets,commit='a'*40,tag='akn-'+source['operation_id']+'-eu-law-graph')
        publish.check_edition(source,new,source['reviews'])
        for changes in (dict(name='akn4eu.rl'),dict(sha256='1'*64),dict(repo=source['repo']),dict(size=100),dict(assets=source['assets']),dict(predecessor='c'*64)):
            with self.assertRaises(ValueError): publish.check_edition(source,dict(new,**changes),source['reviews'])
