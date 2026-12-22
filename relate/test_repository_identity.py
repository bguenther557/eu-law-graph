"""The repository can move; the provenance of a released graph cannot."""
import json
from pathlib import Path
import unittest
import publish
import reader
import release

ROOT = Path(__file__).resolve().parents[1]
SLUG = 'bguenther557/eu-law-graph'


class RepositoryIdentity(unittest.TestCase):
    def test_release_route(self):
        self.assertEqual(publish.REPO, SLUG)
        self.assertEqual(release.REPO, SLUG)
        self.assertEqual(reader.REPOSITORY, SLUG)
        workflow = (ROOT / '.github/workflows/akn4eu-release.yml').read_text()
        import re
        jobs = re.split(r'^  ([a-z_]+):\s*$', workflow.split('\njobs:\n', 1)[1], flags=re.M)
        self.assertEqual(jobs[1::2], ['build', 'transfer', 'publish'])
        for name, body in zip(jobs[1::2], jobs[2::2], strict=True):
            with self.subTest(job=name):
                condition = body.split('    if:', 1)[1].split('    runs-on:', 1)[0]
                for guard in (f"github.repository == '{SLUG}'", "github.repository_id == '1312709195'",
                              "github.actor == 'bguenther557'", "github.ref == 'refs/heads/main'"):
                    self.assertEqual(condition.count(guard), 1)
        env = dict(GITHUB_ACTIONS='true', GITHUB_REPOSITORY=SLUG,
                   GITHUB_REPOSITORY_ID='1312709195', GITHUB_ACTOR='bguenther557',
                   GITHUB_EVENT_NAME='workflow_dispatch', GITHUB_REF='refs/heads/main',
                   GITHUB_SHA='b'*40, OP='c'*64, EXPECTED='a'*64)
        publish.check_env(env)
        for change in (dict(GITHUB_REPOSITORY='bguenther557/AKN4EU'),
                       dict(GITHUB_REPOSITORY_ID='1'), dict(GITHUB_ACTOR='other')):
            with self.assertRaises(ValueError):
                publish.check_env(dict(env, **change))

    def test_no_arbitrary_legacy_manifest(self):
        current = json.loads((ROOT / 'current.json').read_bytes())
        self.assertEqual(reader._manifest(current), current)
        for repo in ('bguenther557/AKN4EU', 'other/eu-law-graph'):
            with self.assertRaises(ValueError):
                reader._manifest(dict(current, repo=repo, asset_id=current['asset_id'] + 1))

    def test_public_identity(self):
        readme = (ROOT / 'README.md').read_text()
        self.assertTrue(readme.startswith('# EU Law Graph\n'))
        self.assertIn('docs/TRADEMARK_POLICY.md', readme)
        self.assertTrue((ROOT / 'docs/TRADEMARK_POLICY.md').is_file())
        self.assertNotIn('github.com/bguenther557/AKN4EU', readme)
