"""Bounded truecolor PNG check for managed tangent-normal data only."""

import hashlib
import struct
import zlib
from pathlib import Path

from .contract import WorkflowError

FORMAT = 'PNG_RGB16'
CONVENTION = 'TANGENT_OPENGL'
SOCKET = 'normal_rgb'
NORMAL_SOCKET = 'normal_vector'
COLOR_SPACE = 'Non-Color'
MAX_DIMENSION = 4096
MAX_FILE_BYTES = 128 * 1024 * 1024
PNG_SIGNATURE = b'\x89PNG\r\n\x1a\n'


def _invalid(message):
    raise WorkflowError('INVALID_REQUEST', 'normal_image requires an opaque RGB16 PNG: ' + message)


def rgb16_dimensions(path):
    """Check the bounded PNG container before giving its staged bytes to Blender."""
    path = Path(path)
    if path.suffix.casefold() != '.png' or not 45 <= path.stat().st_size <= MAX_FILE_BYTES:
        _invalid('expected a .png file no larger than 128 MiB')
    with path.open('rb') as stream:
        if stream.read(8) != PNG_SIGNATURE:
            _invalid('wrong file signature')
        size = None
        seen_data = False
        nonempty_data = False
        data_ended = False
        for _ in range(4096):
            header = stream.read(8)
            if len(header) != 8:
                _invalid('missing complete PNG chunks')
            length, kind = struct.unpack('>I4s', header)
            if length > MAX_FILE_BYTES or any(not (65 <= b <= 90 or 97 <= b <= 122) for b in kind):
                _invalid('invalid chunk header')
            if size is None and (kind != b'IHDR' or length != 13):
                _invalid('expected the 13-byte IHDR first')
            if kind in (b'tRNS', b'acTL', b'fcTL', b'fdAT'):
                _invalid('transparency and animation are not normal-image inputs')
            if kind == b'IHDR' and size is not None:
                _invalid('duplicate IHDR')
            if kind == b'IEND' and (length != 0 or not nonempty_data):
                _invalid('missing image data or invalid IEND')
            if kind == b'IDAT':
                if data_ended:
                    _invalid('IDAT chunks must be consecutive')
                seen_data = True
                nonempty_data |= length > 0
            elif seen_data:
                data_ended = True
            checksum = zlib.crc32(kind)
            remaining = length
            while remaining:
                expected = min(remaining, 1024 * 1024)
                block = stream.read(expected)
                if len(block) != expected:
                    _invalid('truncated chunk data')
                if kind == b'IHDR':
                    w, h, depth, color, compression, filter_method, interlace = struct.unpack('>IIBBBBB', block)
                    if (depth, color, compression, filter_method) != (16, 2, 0, 0) or interlace not in (0, 1):
                        _invalid('IHDR is not 16-bit RGB')
                    if not 1 <= w <= MAX_DIMENSION or not 1 <= h <= MAX_DIMENSION:
                        _invalid('dimensions must be in 1..4096 pixels per side')
                    size = (w, h)
                checksum = zlib.crc32(block, checksum)
                remaining -= len(block)
            if stream.read(4) != struct.pack('>I', checksum):
                _invalid('chunk CRC does not match')
            if kind == b'IEND':
                if stream.read(1):
                    _invalid('unexpected bytes after IEND')
                return size
    _invalid('PNG chunk count exceeds 4096')


def packed_identity(image, document):
    """Prove the worker retained the source bytes, not a re-encoded texture."""
    if (image is None or image.library or image.override_library or image.source != 'FILE'
            or image.colorspace_settings.name != COLOR_SPACE or len(image.packed_files) != 1
            or not image.packed_file or not image.is_float or not image.has_data):
        raise WorkflowError('VALIDATION_FAILED', 'Managed tangent normal must be a decoded, packed local Non-Color still')
    if not image.packed_file.size or image.packed_file.size > MAX_FILE_BYTES:
        raise WorkflowError('VALIDATION_FAILED', 'Managed tangent normal packed size is invalid')
    sha = hashlib.sha256(image.packed_file.data).hexdigest()
    if sha != document['expected_sha256']:
        raise WorkflowError('CONFLICT', 'Packed tangent normal bytes differ from the approved source')
    return {'format': FORMAT, 'color_space': COLOR_SPACE, 'convention': CONVENTION,
            'group_output': NORMAL_SOCKET, 'raw_group_output': SOCKET,
            'size': list(image.size), 'packed_sha256': sha}
