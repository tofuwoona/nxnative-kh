"""Source-only checks for direct KH Program 0 RomFS staging; no game data or device.

Program 0's RomFS is staged as the same indexed sibling image upstream already uses for a
NUP's other programs (romfs_programs/0.img beside this program's own RomFS; main.m's
DM_ROMFS_PROGRAMS, hle_fs.c program_romfs). KH1/KH2 direct apps additionally fail closed,
at both packaging time (build_ipa.sh / stage_resources.sh) and boot time (main.m), when that
sibling image is missing or malformed -- never silently falling back to the child's own RomFS.
"""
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
sys.path.insert(0, str(ROOT / 'dm/tools'))
import romfs_image  # noqa: E402


class DirectRomFS(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='kh-romfs-', dir=os.environ.get('TMPDIR'))
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.project = self.base / 'project'
        (self.project / 'Gen').mkdir(parents=True)
        (self.project / 'Gen/dm.xcconfig').write_text('')
        self.direct = self.base / 'direct'
        self.direct.mkdir()
        self.shaders = self.base / 'shaders'
        self.shaders.mkdir()
        (self.shaders / 'test.metallib').write_bytes(b'fixture')
        (self.direct / 'kh2_fifth.pkg').write_bytes(b'direct fixture')
        self.app = self.base / 'out/DmIOS.app'
        self.app.mkdir(parents=True)
        (self.app / 'original').write_text('keep')

    def pack_program0(self, markers=('Mare.pkg', 'SettingMenu.hed', 'SettingMenu.pkg'), content=b'program zero fixture'):
        source = self.base / 'program0_src'
        source.mkdir()
        for name in markers:
            (source / name).write_bytes(content)
        # Beside (a sibling of) self.direct, which stands in for "$ROMFS": dirname($ROMFS)/romfs_programs/0.img.
        programs_dir = self.base / 'romfs_programs'
        programs_dir.mkdir(exist_ok=True)
        romfs_image.pack(source, programs_dir / '0.img')

    def prepare(self, game='010090C022978003'):
        cmd = [sys.executable, str(TOOLS / 'gen_resources.py'), str(self.project),
               str(self.direct), 'kh2_fifth.pkg', str(self.shaders), 'vk', '',
               str(self.base / 'derived'), str(ROOT / 'dm/gfx/nvn/dmsh_chain.h')]
        subprocess.run(cmd, check=True, env=dict(os.environ, GAME=game))

    def stage(self):
        env = dict(os.environ, PLATFORM_NAME='iphoneos', SRCROOT=str(self.project),
                   TARGET_BUILD_DIR=str(self.app.parent), UNLOCALIZED_RESOURCES_FOLDER_PATH=self.app.name)
        return subprocess.run(['bash', str(TOOLS / 'stage_resources.sh')],
                              env=env, text=True, capture_output=True)

    def test_direct_program_stages_sibling_program0_image(self):
        self.pack_program0()
        self.prepare()
        result = self.stage()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.app / 'romfs/kh2_fifth.pkg').read_bytes(), b'direct fixture')
        self.assertTrue((self.app / 'romfs_programs/0.img').is_file())
        self.assertEqual((self.app / 'original').read_text(), 'keep')

    def test_missing_program0_image_fails_before_touching_app(self):
        self.prepare()   # no romfs_programs/0.img at all
        result = self.stage()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('romfs_programs/0.img', result.stderr)
        self.assertFalse((self.app / 'romfs').exists())
        self.assertEqual((self.app / 'original').read_text(), 'keep')

    def test_missing_one_marker_fails_before_touching_app(self):
        self.pack_program0(markers=('Mare.pkg', 'SettingMenu.pkg'))   # SettingMenu.hed missing
        self.prepare()
        result = self.stage()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('romfs_programs/0.img', result.stderr)
        self.assertFalse((self.app / 'romfs').exists())
        self.assertEqual((self.app / 'original').read_text(), 'keep')

    def test_malformed_program0_image_fails_before_touching_app(self):
        programs_dir = self.base / 'romfs_programs'
        programs_dir.mkdir()
        (programs_dir / '0.img').write_bytes(b'not a romfs image')
        self.prepare()
        result = self.stage()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.app / 'romfs').exists())
        self.assertEqual((self.app / 'original').read_text(), 'keep')

    def test_non_direct_packaging_does_not_require_program0(self):
        self.prepare(game='0100000000000000')
        result = self.stage()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.app / 'romfs_programs').exists())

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
