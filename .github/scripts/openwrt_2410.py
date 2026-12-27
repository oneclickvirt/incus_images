"""Build the missing guest VSOCK transport for the retained OpenWrt x86 VM."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from append_image_actions import serialize
from verify_image_definitions import verify


KERNEL = '6.6.144'
SDK = 'openwrt-sdk-24.10.8-x86-64_gcc-13.3.0_musl.Linux-x86_64'
MODULE = 'vmw_vsock_virtio_transport'
SDK_URL = f'https://downloads.openwrt.org/releases/24.10.8/targets/x86/64/{SDK}.tar.zst'
SDK_HASH = 'ac4a0405d2eea821b06f93c14ba13ffa90ad0457648903df7dde02570027ab21'
SOURCE_URL = f'https://raw.githubusercontent.com/gregkh/linux/v{KERNEL}/net/vmw_vsock/virtio_transport.c'
SOURCE_HASH = '1446e3ff59c0b469ad0ece2d3c48b9d24fc66f0b4ab8ef306e852869e2858fb7'


def download(url, digest, path):
    subprocess.run(['curl', '--proto', '=https', '-fsSL', '--retry', '3', '--max-time', '360',
                    url, '-o', str(path)], check=True)
    with path.open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != digest:
            raise ValueError('OpenWrt build input checksum mismatch: ' + path.name)


def build_module(directory):
    # The official 24.10.8 kernel includes the common transport symbols, but
    # not the virtio guest driver. Build only that upstream GPLv2 module.
    download(SOURCE_URL, SOURCE_HASH, directory / 'virtio_transport.c')
    (directory / 'Makefile').write_text(
        f'obj-m := {MODULE}.o\n{MODULE}-objs := virtio_transport.o\n')
    with tempfile.TemporaryDirectory() as folder:
        sdk = Path(folder) / SDK
        archive = Path(folder) / 'sdk.tar.zst'
        download(SDK_URL, SDK_HASH, archive)
        subprocess.run(['tar', '--no-same-owner', '-xf', str(archive), '-C', folder], check=True)
        tree = sdk / 'build_dir/target-x86_64_musl/linux-x86_64' / ('linux-' + KERNEL)
        staging = sdk / 'staging_dir'
        bins = [staging / 'toolchain-x86_64_gcc-13.3.0_musl/bin', staging / 'host/bin']
        env = dict(os.environ, STAGING_DIR=str(staging),
                   PATH=os.pathsep.join([*(str(p) for p in bins), os.environ['PATH']]))
        subprocess.run(['make', '-C', str(tree), 'ARCH=x86_64', 'CROSS_COMPILE=x86_64-openwrt-linux-musl-',
                        'M=' + str(directory), 'modules'], env=env, check=True)
    if not (directory / (MODULE + '.ko')).is_file():
        raise ValueError('Missing virtio VSOCK kernel module')


def definition(original, directory):
    """Derive a private copy for this one build, leaving the refreshed APK recipe intact."""
    doc = verify(original)
    sets = [s for s in doc['packages']['sets'] if s.get('types') == ['vm']
            and s.get('action') == 'install' and 'kmod-vsock-virtio' in s['packages']]
    if (doc['source']['downloader'] != 'openwrt-http' or len(sets) != 1
            or not any(f['generator'] == 'incus-agent' for f in doc['files'])):
        raise ValueError('OpenWrt VM dependencies changed')
    sets[0]['packages'].remove('kmod-vsock-virtio')
    if not sets[0]['packages']:
        doc['packages']['sets'].remove(sets[0])
    # A later micro release may switch kernels. Never mix kernel ABIs.
    doc['actions'].insert(0, {'trigger': 'post-unpack', 'types': ['vm'], 'action':
        f"""#!/bin/sh
set -eu
test -d /lib/modules/{KERNEL} && grep -qx "DISTRIB_RELEASE='24.10.8'" /etc/openwrt_release || {{
  echo 'OpenWrt version changed. Refresh the pinned SDK and Linux source together.' >&2
  exit 1
}}
"""})
    for name, path in [(MODULE + '.ko', f'/lib/modules/{KERNEL}/{MODULE}.ko'),
                       ('virtio_transport.c', '/usr/share/vsock/virtio_transport.c'),
                       ('Makefile', '/usr/share/vsock/Makefile')]:
        doc['files'].append({'generator': 'copy', 'types': ['vm'], 'mode': '0644',
                             'source': str(directory / name), 'path': path})
    doc['files'].append({'generator': 'dump', 'types': ['vm'], 'mode': '0644',
                         'path': '/etc/modules.d/40-vsock-virtio', 'content': MODULE + '\n'})
    return serialize(doc)


if __name__ == '__main__':
    output = Path(sys.argv[2]).resolve()
    recipe = definition(Path(sys.argv[1]).read_text(), output)
    build_module(output)
    (output / 'openwrt.yaml').write_text(recipe)
