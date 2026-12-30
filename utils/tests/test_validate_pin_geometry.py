"""Mutation tests on temporary copies of the real paired semiconductor SchLibs."""
import shutil
import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import validate_pin_geometry as gate
from pin_geometry_records import CFB, find_symbol_streams, records, parse_pin

ROOT = Path(__file__).resolve().parents[2]


class PinGeometryGateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'Symbols').mkdir()
        for filename in ('MY_LIB_Semiconductors.SchLib',
                         'MY_LIB_Semiconductors_IEC.SchLib'):
            shutil.copyfile(ROOT / 'Symbols' / filename,
                            self.root / 'Symbols' / filename)
        self.iec = self.root / 'Symbols' / 'MY_LIB_Semiconductors_IEC.SchLib'

    def mutate_pin(self, keep_hotspot):
        data = bytearray(self.iec.read_bytes())
        refs = find_symbol_streams(CFB(self.iec).streams())
        for ref, (_, payload, _) in refs.items():
            for kind, raw in records(payload):
                if not kind or data.count(raw) != 1:
                    continue
                pin = parse_pin(raw, 0)
                if pin['length'] < 2:
                    continue
                mutated = bytearray(raw)
                dx, dy = ((1, 0), (0, 1), (-1, 0), (0, -1))[pin['orientation']]
                offset_xyz = 16 + mutated[12]
                length, x, y = struct.unpack_from('<hhh', mutated, offset_xyz)
                if keep_hotspot:
                    # Move the graphic-side anchor one unit, shorten electrical pin
                    # by one unit: coordinate of the connection point is unchanged.
                    struct.pack_into('<hhh', mutated, offset_xyz, length - 1, x + dx, y + dy)
                else:
                    struct.pack_into('<h', mutated, offset_xyz, length + 1)
                offset = data.index(raw)
                data[offset:offset + len(raw)] = mutated
                self.iec.write_bytes(data)
                return
        self.fail('No contiguous unique raw pin record for mutation')

    def test_baseline(self):
        self.assertTrue(gate.audit(self.root)['pass'])

    def test_moved_hotspot_is_rejected(self):
        self.mutate_pin(keep_hotspot=False)
        audit = gate.audit(self.root)
        self.assertFalse(audit['pass'])
        self.assertTrue(any(c['field'] == 'hot'
                            for p in audit['pairs'] for c in p['critical']))

    def test_changed_body_same_hotspot_is_informational(self):
        before = gate.audit(self.root)['counts']['different_body_length_records']
        self.mutate_pin(keep_hotspot=True)
        audit = gate.audit(self.root)
        self.assertTrue(audit['pass'])
        self.assertEqual(audit['counts']['different_body_length_records'], before + 1)

    def test_variable_length_description_keeps_coordinates(self):
        refs = find_symbol_streams(CFB(self.iec).streams())
        for _, payload, _ in refs.values():
            for kind, raw in records(payload):
                if not kind or raw[12] != 0:
                    continue
                old = parse_pin(raw, 0)
                changed = raw[:12] + bytes([3]) + b'abc' + raw[13:]
                new = parse_pin(changed, 0)
                for key in ('hot', 'body', 'length', 'number', 'name',
                            'orientation', 'electrical', 'formal_type', 'symbols'):
                    self.assertEqual(old[key], new[key])
                return
        self.fail('No pin with empty description for fixture')

    def test_truncated_record_fails(self):
        with self.assertRaises(ValueError):
            list(records(b'\x08\x00\x00\x00ab'))


if __name__ == '__main__':
    unittest.main()
