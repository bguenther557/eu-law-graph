"""The former release entry point must not accept, stage or publish anything."""
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
class Retirement(unittest.TestCase):
    def test_retired_entrypoint_has_no_dispatch_or_permissions(self):
        path=ROOT/'.github/workflows/graph-package.yml'
        self.assertEqual(path.read_text(),'''name: Retired package publisher
on:
  workflow_call:
permissions: {}
jobs:
  retired:
    runs-on: ubuntu-24.04
    permissions: {}
    steps:
      - name: Refuse publication
        run: |
          echo 'This publication route is retired. No release action has been taken.' >&2
          exit 1
''')
    def test_publication_is_not_an_active_instruction(self):
        self.assertIn('Publication is paused.',(ROOT/'relate/PACKAGE.md').read_text())
        self.assertNotIn('Use the [signed package publisher]',(ROOT/'relate/BATCH.md').read_text())
        self.assertIn('not available for new releases',(ROOT/'README.md').read_text())
