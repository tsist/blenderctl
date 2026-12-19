"""Resolve the pinned Linux UV companion without importing from PYTHONPATH."""
import hashlib
import importlib.abc
import importlib.util
import os
from pathlib import Path
import sys

from protocol import Failure

PACKAGE = 'uv_workflow_addon'
ENV = 'BLENDERCTL_LINUX_UV_ADDON'
SOURCE_COMMIT = '6c16346b576f4705486502672ecd95d8d27e6b01'
FILES = {
    '__init__.py': '65fdc6ddb1349e7ee22eb4e6d9d16d8e3a0f4fd9386a9bd5662b76b7cd86f502',
    '_ui_kit/__init__.py': '45817192185bb89c37e55f05172d3a069dcea26815f0619c796aea1141dbb305',
    '_ui_kit/hud_overlay.py': '5c8c441cfe6b5486c458ed8787530ba43a7713f2323787c5f8ccb774e36fbebb',
    '_ui_kit/icons.py': 'b0e9ff36dda9a13d932dbe84e0fbbd7f1ab7ed4b019483a5b7a75d3be1e95be2',
    '_ui_kit/job_runner.py': 'c6444283c0db59297b051f7e2742b8cec4f2065eac37befa70ef1ecf1e3ed6e4',
    '_ui_kit/layout_kit.py': '8667077d9f6724a3f546fddf7a3e9b30dd867d8c5e91d92a3b7762760b7ea635',
    '_ui_kit/sidebar_dock.py': '2f7828bb48be41983dc75b32c60495fcf840b05b51484feea5e0970dc0266572',
    '_ui_kit/theme_tokens.py': '2d3035966030d949629190a54c4a7eb60705487409bd6f31bd0652b976905900',
    'artist_ui.py': '81683383fb0cbcaf3908e4423b49db3c0190fda9f8921449f478356db440eb22',
    'auto_repair.py': '902aa224d026fc548deb2ff839dfdd12e35b88a46b78d2416e62ff572c094234',
    'blender_manifest.toml': '5355dd680aeea8a4bd0db8ba5cd1762248509c2f392f03b495fdad70d3d0e537',
    'checker_worker.py': '83b1ed12301a0a3c1890430ed97bf4335c124bf0878682086ed1836b67a31ef6',
    'conform_math.py': '19b54e19d03e576fb688f2d5be4fa9de1a7f8f5e31b2facb2da5713e090de810',
    'consumers.py': 'e919dbc049c4cf3e776e619dd127b9c279ed8cde22bc85a10fbc7f1943683ac7',
    'contract.py': 'c68fc342e4795b4bd4cc3eb5eb1da7c0eb76e67d5728942cf878717a0be10991',
    'core.py': '69f45c2fefc86ec05c951393edbd8ee2cf92ac624c21ab7466a57598b62dbba5',
    'diagnostics.py': '016e378e10503490f2d0ff251acdaa97a909c5399249a90ca52004894ebc17aa',
    'editing.py': 'da0ee9d4f1fe538c3c31bc7d31b25ce9188f997fbf69eb0f6cbcef6725d7e087',
    'editing_math.py': 'cf8f692a88677a947b3c795525446a225f65c8066961b7e1920eed99ca29e0c9',
    'geometry_diagnostics.py': 'e3e33435ab3534ff2f2f1c82467ba73a899c5396fc6c867c57f06a703171e557',
    'grid_transfer.py': '694890412b2cb306692d526bc605d9f5338b336c67fd601c7571cb60444478d0',
    'integrity.py': '7a5ad4671e8b05ad47431f5b0d065aadd086b1e28e245c56d3f09e62dab8e0d2',
    'island_tools.py': 'a98ebf9507af6db5fa398ebee2f35c8b11b4e88fb1c3d47b7451bc008a7eff6f',
    'job_ui.py': 'b82fbf5f78e065a9a33e7544799a9e064e94e46ad3f3cc48628802618e1bc0da',
    'lightmap.py': 'c2a4fc579ddf7cadfef4cd04247584b51522284c05ddd60b0b5736babf64d6b2',
    'local_solver.py': '7cb593a4cf6ee643be6cce0b71d234581ec746559b520a9eaf7d6a2b00d43fa7',
    'management.py': 'fd2b0aeeb6e56da6cf15b6067f6765dac6d4870ad7e55eb11a943d167f6cd6b7',
    'metrics.py': '1e37b99807ce10628138d1ed5cecb26cb4664beb4ae6a8851f48fedcbd4e8c8c',
    'micro_island_merge.py': '010d204f8d590296ba7c3278c0dea82035caf68990e646da71a7660ec4a3b9f5',
    'packing.py': '89044bec8b5a130d2dedd0471a2af5cc2ea6fe84cce595dd6d4f9d52767e7a3b',
    'policies.py': '812d5999d9835b7cd9063ede3277054bf52180892be8a8901ddb2c1c7214ccab',
    'recipes.py': 'eaba265c474a466476ab6a41ba96b30c4886560ffa3d566c9afded0bb630d5f7',
    'rectangular.py': '75d40e666c2c502c204755ae281bd124e6e8ee6f9a9f75a11e100d440dac7ec4',
    'seams_helper.py': 'e1f27bff87414c9c55c21a1e12e574b77f72372b058b8215b1d8e60d132eaa50',
    'splitting.py': '490ab233b7c9d71e1ae0ec4afa5ff460775371bfb9d59f1d9aa6cd88c3888482',
    'stitching.py': 'c69dfbf7834b86223142e31810a61b33a89cd71558334fe4ae042691adfa784b',
    'surface.py': 'c75e461b4ada9f2961b4060ad6b6f3f296cc6436b22426fe6b7d43a37e7dbacd',
    'surface_contract.py': 'fd02c4542eae483a13dc7d9777ac24765ae899cf1a0ad308b2a95623c9e76749',
    'surface_ui.py': 'd292d10777db1733f273ec67fd8991d05118e6b20c6b2b4719e83fd602386469',
    'transfer.py': '0a4f731524b85f4d028e0921b574747b5cdd19c37a6cef68f57d5c85a5c9d5bd',
    'transfer_contract.py': '57c59e56ec68a565f1f3de916364b9edd9e9e5b8cfc50fbef6224ec16a004e59',
    'transfer_math.py': '5adc3eb167d6f2db589584979d2aaf925cadb13a9055e9fc69e2c2bfc57dbe5f',
    'udim.py': '20a84676e42cb1ec3f70ba50d316a2bde4bf60f2d1923d23ad422f1ba2b3975a',
    'udim_contract.py': 'de33faf5995166978cdfbf092b560ebff0be09dfd9a059cd2579c2edf33f04f3',
    'udim_measure.py': '940187221d0520c564dc65a789206a9862102859f5b35e3dfa21f8b9595dbaa7',
    'ui.py': '96290c097fed1fec1b5bb3055fe921fbc177800e5560b66b6a1a7772305d8d6a',
}
_loaded = None


class _PinnedSources(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def __init__(self, root, blobs):
        self.root = root
        self.modules = {}
        for name, data in blobs.items():
            path = Path(name)
            if path.suffix != '.py':
                continue
            suffix = path.with_suffix('').parts
            is_package = suffix[-1] == '__init__'
            qualified = '.'.join((PACKAGE, *(suffix[:-1] if is_package else suffix)))
            self.modules[qualified] = (root / path, data, is_package)

    def find_spec(self, fullname, path=None, target=None):
        if fullname != PACKAGE and not fullname.startswith(PACKAGE + '.'):
            return None
        if fullname not in self.modules:
            raise ModuleNotFoundError('Module is outside the pinned UV companion: ' + fullname)
        filename, _, is_package = self.modules[fullname]
        # No discovered bytecode or unchecked neighbouring source files are loaded.
        return importlib.util.spec_from_file_location(
            fullname, filename, loader=self,
            submodule_search_locations=[] if is_package else None)

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        filename, data, _ = self.modules[module.__name__]
        # Only bytes verified against FILES before this finder was installed.
        exec(compile(data, str(filename), 'exec', dont_inherit=True), module.__dict__)


def bind(default):
    global _loaded
    root = Path(os.environ.get(ENV, str(default)))
    if not root.is_absolute() or '..' in root.parts:
        raise Failure('INVALID_REQUEST', ENV + ' must name an absolute UV 0.9.0 package directory')
    if _loaded is not None:
        if _loaded != root:
            raise Failure('CONFLICT', 'UV companion location changed in this process')
        return root
    if not root.is_dir():
        raise Failure('NOT_FOUND', f'UV Workflow 0.9.0 is missing at {root}; set {ENV} to tools/uv_workflow_addon from tsist/blender-uv-workflow {SOURCE_COMMIT}')
    if any(name == PACKAGE or name.startswith(PACKAGE + '.') for name in sys.modules):
        raise Failure('CONFLICT', 'Unpinned UV companion was already imported')
    from linux_file_guard import LinuxFileGuard
    blobs = {}
    for name, expected in FILES.items():
        try:
            with LinuxFileGuard(root / name) as guard:
                # 0.9.0 production modules are all well below 1 MiB.
                chunks = iter(guard.chunks())
                data = next(chunks, b'')
                if next(chunks, b''):
                    raise Failure('CONFLICT', 'UV companion file exceeds its pinned size: ' + name)
        except Failure as error:
            raise Failure(error.code, f'Cannot bind pinned UV Workflow 0.9.0 file {name}: {error}') from error
        if hashlib.sha256(data).hexdigest() != expected:
            raise Failure('CONFLICT', 'UV companion does not match the pinned 0.9.0 source: ' + name)
        blobs[name] = data
    sys.meta_path.insert(0, _PinnedSources(root, blobs))
    _loaded = root
    return root
