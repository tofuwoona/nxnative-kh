"""Direct KH1/KH2 packaging rejects the collection launcher's patched main."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
PROFILES = ROOT / 'dm/games/010090C022978000/direct-profiles'
CHECKER = ROOT / 'dm/ios/tools/check_kh2_direct_patch.py'
COLLECTION_MAIN = '95cb70f6ac62647258336dfebdea3742'


class DirectPatchGuard(unittest.TestCase):
    def test_direct_program_build_identity(self):
        for game in ('010090C022978001', '010090C022978003'):
            profile = PROFILES / game / 'game.tsv'
            build = next(row.split('\t') for row in profile.read_text().splitlines()
                         if row.startswith('build\tv0\t'))
            expected = next(field.split('=', 1)[1] for field in build if field.startswith('main='))
            with self.subTest(game=game), tempfile.TemporaryDirectory(prefix='kh-direct-guard-') as tmp:
                patched = Path(tmp)
                (patched / 'main.patched.bin').write_bytes(b'synthetic fixture, not guest code')
                for actual, code in ((COLLECTION_MAIN, 1), (expected, 0)):
                    (patched / 'main.fixups.tsv').write_text(f'# BUILD_ID\t{actual}\n')
                    result = subprocess.run([sys.executable, str(CHECKER), str(profile), 'v0', str(patched)],
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, code, result.stdout + result.stderr)


if __name__ == '__main__': unittest.main()
