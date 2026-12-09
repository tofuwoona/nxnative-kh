"""Source-only checks for direct KH Program 0 RomFS staging; no game data or device."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile
from dm.ios.tools.check_kh2_direct_patch import check as check_direct_patch

ROOT = Path(__file__).resolve().parents[3]
TOOLS = ROOT / 'dm/ios/tools'


class DirectRomFS(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='kh-romfs-', dir=os.environ.get('TMPDIR'))
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.project = self.base / 'project'
        (self.project / 'Gen').mkdir(parents=True)
        (self.project / 'Gen/dm.xcconfig').write_text('')
        self.direct = self.base / 'direct'
        self.parent = self.base / 'parent'
        self.shaders = self.base / 'shaders'
        self.direct.mkdir()
        self.parent.mkdir()
        self.shaders.mkdir()
        (self.direct / 'kh2_fifth.pkg').write_bytes(b'direct fixture')
        for name in ('Mare.pkg', 'SettingMenu.hed', 'SettingMenu.pkg'):
            (self.parent / name).write_bytes(b'program zero fixture')
        (self.shaders / 'test.metallib').write_bytes(b'fixture')
        self.app = self.base / 'out/DmIOS.app'
        self.app.mkdir(parents=True)
        (self.app / 'original').write_text('keep')

    def prepare(self, parent):
        cmd = [sys.executable, str(TOOLS / 'gen_resources.py'), str(self.project),
               str(self.direct), 'kh2_fifth.pkg', str(self.shaders), 'vk', '',
               str(self.base / 'derived'), str(ROOT / 'dm/gfx/nvn/dmsh_chain.h'),
               str(parent) if parent else '']
        subprocess.run(cmd, check=True)

    def stage(self):
        env = dict(os.environ, PLATFORM_NAME='iphoneos', SRCROOT=str(self.project),
                   TARGET_BUILD_DIR=str(self.app.parent), UNLOCALIZED_RESOURCES_FOLDER_PATH=self.app.name)
        return subprocess.run(['bash', str(TOOLS / 'stage_resources.sh')],
                              env=env, text=True, capture_output=True)

    def test_direct_program_stages_distinct_romfs(self):
        self.prepare(self.parent)
        result = self.stage()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.app / 'romfs/kh2_fifth.pkg').read_bytes(), b'direct fixture')
        self.assertEqual((self.app / 'romfs_program0/Mare.pkg').read_bytes(), b'program zero fixture')
        self.assertEqual((self.app / 'romfs_program0/SettingMenu.pkg').read_bytes(), b'program zero fixture')
        self.assertEqual((self.app / 'original').read_text(), 'keep')

    def test_missing_parent_marker_fails_before_touching_app(self):
        self.prepare(self.parent)
        (self.parent / 'SettingMenu.hed').unlink()
        result = self.stage()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('SettingMenu.hed', result.stderr)
        self.assertFalse((self.app / 'romfs').exists())
        self.assertEqual((self.app / 'original').read_text(), 'keep')

    def test_non_direct_packaging_does_not_require_parent(self):
        self.prepare(None)
        result = self.stage()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.app / 'romfs_program0').exists())

    def test_unsigned_ipa_maps_both_program_romfs_trees(self):
        archive = self.base / 'fixture.ipa'
        path = 'Payload/DmIOS.app'
        cmd = [sys.executable, str(TOOLS / 'pack_ipa.py'), str(archive),
               '--store', '.pkg', '--skip', f'{path}/romfs',
               '--skip', f'{path}/romfs_program0', f'{path}={self.app}',
               f'{path}/romfs={self.direct}', f'{path}/romfs_program0={self.parent}']
        result = subprocess.run(cmd, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        with zipfile.ZipFile(archive) as ipa:
            self.assertEqual(ipa.testzip(), None)
            self.assertEqual(len(ipa.namelist()), len(set(ipa.namelist())))
            self.assertEqual(ipa.read(f'{path}/romfs/kh2_fifth.pkg'), b'direct fixture')
            self.assertEqual(ipa.read(f'{path}/romfs_program0/SettingMenu.pkg'), b'program zero fixture')

    def test_both_direct_programs_reject_launcher_modules(self):
        patched = self.base / 'patched'
        patched.mkdir()
        (patched / 'main.patched.bin').write_bytes(b'fixture, not executable')
        for program in ('001', '003'):
            profile = ROOT / f'dm/games/010090C022978000/direct-profiles/010090C022978{program}/game.tsv'
            build = next(line for line in profile.read_text().splitlines() if line.startswith('build\tv0\t'))
            expected = next(field.split('=', 1)[1] for field in build.split('\t') if field.startswith('main='))
            (patched / 'main.fixups.tsv').write_text(f'# BUILD_ID\t{expected}\n')
            check_direct_patch(profile, 'v0', patched)
            (patched / 'main.fixups.tsv').write_text('# BUILD_ID\t95cb70f6ac62647258336dfebdea3742\n')
            with self.assertRaisesRegex(ValueError, f'Program {int(program)}'):
                check_direct_patch(profile, 'v0', patched)


if __name__ == '__main__':
    unittest.main()
