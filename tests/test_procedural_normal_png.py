"""Host contracts for one distinct packed RGB16 tangent-normal input."""
import copy
import struct
from pathlib import Path
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from material_workflow_addon import procedural_contract as pc, procedural_normal_png as png


def chunk(kind, data):
    return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))


def picture(rgb=(32769, 56030, 55850), *, depth=16, color=2, width=8, height=8, extra=b''):
    count = {0: 1, 2: 3, 6: 4}[color]
    channels = (rgb + (65535,))[:count]
    sample = struct.pack('>' + ('H' if depth == 16 else 'B') * count,
                         *(channels if depth == 16 else tuple(x >> 8 for x in channels)))
    line = b'\0' + sample * min(width, 8)
    header = struct.pack('>IIBBBBB', width, height, depth, color, 0, 0, 0)
    return (png.PNG_SIGNATURE + chunk(b'IHDR', header)
            + extra + chunk(b'IDAT', zlib.compress(line * height)) + chunk(b'IEND', b''))


def manifest(normal=None, *, target='Fixture', material_id='normal_probe'):
    doc = {'schema_version': '2.0', 'context': {'scene': 'Scene', 'view_layer': 'ViewLayer'},
           'target': {'object': target, 'uv_layer': 'UVMap'},
           'material': {'id': material_id, 'name': 'Normal Fixture Donor'},
           'signals': [{'id': 'rough', 'type': 'constant', 'inputs': {}, 'parameters': {'value': .47}}],
           'layers': [{'id': 'base', 'name': 'Base', 'channels': {'roughness': 'rough'}}],
           'preview': {'engine': 'CYCLES', 'device': {'backend': 'CPU'}, 'samples': 2,
                       'width': 96, 'height': 96, 'views': [{'id': 'front'}]}}
    if normal is not None:
        doc['normal_image'] = normal
    return doc


def descriptor(path, digest):
    return {'file': str(path), 'expected_sha256': digest,
            'format': 'PNG_RGB16', 'color_space': 'Non-Color', 'convention': 'TANGENT_OPENGL'}


class NormalPNG(unittest.TestCase):
    def test_container_and_format_boundary(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'tangent.png'
            path.write_bytes(picture(extra=chunk(b'sRGB', b'\0')))
            self.assertEqual(png.rgb16_dimensions(path), (8, 8))
            bad = [picture(depth=8), picture(color=0), picture(color=6),
                   picture(width=4097), picture(extra=chunk(b'tRNS', b'\0' * 6)),
                   picture(extra=chunk(b'acTL', b'\0' * 8)), picture()[:-3],
                   picture() + b'\x00', picture()[:-1] + b'\x01', b'not a PNG']
            for value in bad:
                path.write_bytes(value)
                with self.subTest(prefix=value[:24], length=len(value)), self.assertRaises(pc.WorkflowError):
                    png.rgb16_dimensions(path)

    def test_distinct_non_color_descriptor_only(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            normal = descriptor(root / 'normal.png', '1' * 64)
            doc = manifest(normal)
            self.assertNotIn('normal_image', pc.normalize_manifest(manifest()))
            self.assertEqual(pc.normalize_manifest(doc)['normal_image'], normal)
            self.assertEqual(pc.image_documents(doc), [normal])
            self.assertEqual(pc.signal_types(doc), {'rough': 'VALUE'})
            for tag, invalid in [('convention', 'DIRECTX'), ('format', 'PNG_RGB8'),
                                 ('color_space', 'sRGB'), ('file', str(root / 'normal.exr'))]:
                with self.subTest(tag=tag), self.assertRaises(pc.WorkflowError):
                    pc.normalize_manifest(manifest({**normal, tag: invalid}))
            for channel in ('roughness', 'base_color'):
                bad = copy.deepcopy(doc)
                bad['layers'][0]['channels'][channel] = 'normal_image'
                with self.subTest(channel=channel), self.assertRaisesRegex(pc.WorkflowError, 'unknown signal'):
                    pc.normalize_manifest(bad)
            bad = copy.deepcopy(doc)
            bad['signals'].append({'id': 'ordinary', 'type': 'image', 'inputs': {}, 'parameters': {
                'image': {'file': normal['file'], 'expected_sha256': normal['expected_sha256'], 'color_space': 'sRGB'},
                'output': 'COLOR'}})
            with self.assertRaisesRegex(pc.WorkflowError, 'must not also be used'):
                pc.normalize_manifest(bad)

    def test_resource_opt_in_and_old_color_value_modes(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            path = root / 'normal.png'
            normal = descriptor(path, '2' * 64)
            resource = {k: normal[k] for k in ('file', 'expected_sha256')}
            request = {'file': str(root / 'source.blend'), 'expected_sha256': '3' * 64,
                       'manifest': manifest(normal), 'resources': [resource]}
            self.assertEqual(pc.normalize_params(request)['resources'], [resource])
            for resources in ([], [{**resource, 'expected_sha256': '4' * 64}]):
                with self.assertRaisesRegex(pc.WorkflowError, 'same declared file/hash'):
                    pc.normalize_params({**request, 'resources': resources})
            for channel, required in (('COLOR', 'sRGB'), ('VALUE', 'Non-Color')):
                for space in ('sRGB', 'Non-Color'):
                    doc = manifest()
                    doc['signals'].append({'id': 'ordinary', 'type': 'image', 'inputs': {}, 'parameters': {
                        'image': {**resource, 'color_space': space}, 'output': channel}})
                    with self.subTest(channel=channel, space=space):
                        if space == required:
                            self.assertEqual(pc.signal_types(doc)['ordinary'], channel)
                        else:
                            with self.assertRaisesRegex(pc.WorkflowError, 'requires ' + required):
                                pc.normalize_manifest(doc)
