#!/usr/bin/env python3
"""KH direct-only gates must also compile with a runtime multi-program header."""
from pathlib import Path
import re
import unittest

HOST = Path(__file__).resolve().parents[1]
BAD = re.compile(r'^\s*#\s*(?:if|elif)\b[^\n]*\bDM_GAME_PROGRAM_ID\b', re.M)


class KHMultiProgramGates(unittest.TestCase):
    def test_no_preprocessor_gate_uses_runtime_program_id(self):
        offenders = []
        for path in sorted(HOST.glob('*.c')) + sorted(HOST.glob('tests/*.c')):
            for n, line in enumerate(path.read_text(errors='replace').splitlines(), 1):
                if BAD.match(line):
                    offenders.append(f'{path.relative_to(HOST)}:{n}: {line.strip()}')
        self.assertEqual(offenders, [], '\n'.join(offenders))


if __name__ == '__main__': unittest.main()
