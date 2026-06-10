# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec for 微信视频号下载器
打包命令: pyinstaller --clean --noconfirm wx_video_downloader.spec
"""

import sys
from pathlib import Path

_base = Path(r'%SPECPATH%').absolute() if '%SPECPATH%' != r'%SPECPATH%' else Path('.').absolute()

# mitmproxy 大量使用动态导入，必须全部显式声明
hiddenimports = [
    'mitmproxy', 'mitmproxy.addons', 'mitmproxy.addons.default',
    'mitmproxy.addons.termlog', 'mitmproxy.addons.proxyserver',
    'mitmproxy.addons.proxyauth', 'mitmproxy.addons.dumper',
    'mitmproxy.connections', 'mitmproxy.flow', 'mitmproxy.http',
    'mitmproxy.net', 'mitmproxy.net.http', 'mitmproxy.net.tls',
    'mitmproxy.options', 'mitmproxy.proxy', 'mitmproxy.proxy.server',
    'mitmproxy.proxy.mode_servers', 'mitmproxy.tools', 'mitmproxy.tools._main',
    'mitmproxy.tools.main', 'mitmproxy.version', 'mitmproxy.certs',
    'mitmproxy.coretypes', 'mitmproxy.master', 'mitmproxy.utils',
    'mitmproxy.ctx', 'mitmproxy.types', 'mitmproxy.log',
    'mitmproxy.contentviews', 'mitmproxy.command',
    'mitmproxy.flowfilter', 'mitmproxy.io', 'mitmproxy.platform',
    'mitmproxy.proxy.modes', 'mitmproxy.proxy.layers',
    'ldap3', 'passlib', 'pkg_resources', 'importlib.metadata',
    'importlib.resources', 'wsproto', 'h11', 'h2', 'h2.config',
    'h2.connection', 'h2.errors', 'h2.events', 'h2.stream',
    'tornado', 'pyperclip', 'ruamel', 'ruamel.yaml', 'sortedcontainers',
    'urwid', 'cryptography', 'OpenSSL', 'asyncio', 'aioquic', 'aioquic.quic',
    'kaitaistruct', 'Brotli', 'zstandard', 'msgpack', 'publicsuffix2',
    'm3u8', 'Crypto', 'Crypto.Cipher', 'Crypto.Cipher.AES',
    'Crypto.Util', 'Crypto.Util.Padding', 'requests',
    'email.mime.text', 'multiprocessing', 'ctypes',
]

excludes = ['tkinter.test', 'unittest', 'test', 'pytest', 'setuptools']

a = Analysis(
    ['gui.py'],
    pathex=[str(_base)],
    binaries=[],
    datas=[
        ('app_icon.ico', '.'),
    ],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=None)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='WechatVideoDownloader',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='app_icon.ico',
    uac_admin=True,
    version='1.0.0.0',
)
