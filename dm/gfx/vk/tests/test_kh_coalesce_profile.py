#!/usr/bin/env python3
"""Production Vulkan coalescer gate with real direct and collection profiles, CPU only."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[4]
SOURCE = ROOT / 'dm/gfx/vk/hle_vk.m'
GAME = ROOT / 'dm/games/game.py'
PROFILES = ROOT / 'dm/games/010090C022978000/direct-profiles'


def gate_source():
    text = SOURCE.read_text()
    start = text.index('static int vk_diag_on(void) {')
    end = text.index('static pthread_mutex_t g_ab_sampler_mu', start)
    return text[start:end]


C = r'''
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "game_profile.h"
#ifdef DM_GAME_MULTI
static int selected;
const dm_game_t *dm_game_cur(void) {
    for (size_t i = 0; i < sizeof dm_games / sizeof dm_games[0]; ++i)
        if (dm_games[i].program == selected) return &dm_games[i];
    abort();
}
#endif
GATE
int main(int argc, char **argv) {
    if (argc != 2) return 2;
#ifdef DM_GAME_MULTI
    selected = atoi(argv[1]);
#else
    (void)argv;
#endif
    printf("%d,%d\n", vk_coalesce_on(), vk_diag_on());
    return 0;
}
'''


class CoalesceProfileTests(unittest.TestCase):
    def test_kh2_direct_and_multi_select_only_kh2(self):
        with tempfile.TemporaryDirectory(dir=os.environ['TMPDIR'], prefix='kh-coalesce-') as tmp:
            tmp = Path(tmp)
            src = tmp / 'gate.c'
            src.write_text(C.replace('GATE', gate_source()))
            env = dict(os.environ, DM_GAMES_DIR=str(PROFILES), DM_GAMES_FIRST='1')
            for profile, selected in [('010090C022978003', [3]),
                                      ('010090C022978001', [1]),
                                      ('010090C022978000', [0, 1, 3])]:
                subprocess.run(['python3', str(GAME), 'header', profile, str(tmp / 'game_profile.h')],
                               env=env, check=True, capture_output=True, text=True)
                exe = tmp / 'gate'
                compile_result = subprocess.run(['clang', '-std=c11', '-Wall', '-Wextra', '-Werror',
                                                 '-I' + str(tmp), str(src), '-o', str(exe)],
                                                capture_output=True, text=True)
                self.assertEqual(compile_result.returncode, 0, compile_result.stderr)
                for number in selected:
                    for switch in (None, '0', '1'):
                        runenv = dict(os.environ)
                        runenv.pop('DM_VK_COALESCE_PASSES', None)
                        runenv.pop('DM_KH24_DIAG', None)
                        if switch is not None:
                            runenv['DM_VK_COALESCE_PASSES'] = switch
                            runenv['DM_KH24_DIAG'] = switch
                        run = subprocess.run([str(exe), str(number)], env=runenv,
                                             capture_output=True, text=True)
                        self.assertEqual(run.returncode, 0, run.stderr)
                        expected = f"{int(number == 3 and switch != '0')},{int(number == 3 and switch == '1')}"
                        self.assertEqual(run.stdout.strip(), expected,
                                         f'{profile} program={number} switch={switch}')


if __name__ == '__main__': unittest.main()
