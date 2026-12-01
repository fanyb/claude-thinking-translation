"""Exercise a fresh Argos install and both gateway paths with a synthetic provider."""
from contextlib import ExitStack, closing
from errno import EADDRINUSE
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import plistlib
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
from threading import Thread
import time
from urllib.parse import urlencode

from gateway import LEGACY_PORT, desktop_url, origin, serialize, service_port


ORIGINAL = {'type': 'thinking', 'thinking': 'The violet squirrel crossed the bridge.', 'signature': 'synthetic-signature'}
TOOL = {'type': 'tool_use', 'id': 'synthetic-tool', 'name': 'Bash', 'input': {}}
STREAM = [
    {'type': 'message_start', 'message': {'model': 'deepseek-v4-1-flash-261017'}},
    {'type': 'content_block_start', 'index': 0, 'content_block': {'type': 'thinking', 'thinking': ''}},
    {'type': 'content_block_delta', 'index': 0, 'delta': {'type': 'thinking_delta', 'thinking': ORIGINAL['thinking']}},
    {'type': 'content_block_delta', 'index': 0, 'delta': {'type': 'signature_delta', 'signature': ORIGINAL['signature']}},
    {'type': 'content_block_stop', 'index': 0},
    {'type': 'content_block_start', 'index': 1, 'content_block': TOOL},
    {'type': 'content_block_stop', 'index': 1},
    {'type': 'message_delta', 'delta': {'stop_reason': 'tool_use'}},
    {'type': 'message_stop'},
]
TOKEN = 'synthetic-test-key'
AUTH = {'Authorization': 'Bearer ' + TOKEN, 'Content-Type': 'application/json'}
SOURCE = Path(__file__).resolve().parent


class Upstream(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def respond(self, mime, raw, status=200):
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        assert self.path == '/claude-desktop/v1/models' and self.headers['Authorization'] == AUTH['Authorization']
        self.respond('application/json', b'{"data":[]}')

    def do_POST(self):
        assert self.path in ('/v1/messages', '/claude-desktop/v1/messages')
        data = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        if data.get('messages'):
            correct = data['messages'][0]['content'] == [ORIGINAL, TOOL]
            self.respond('text/event-stream', serialize(STREAM[-1]), 200 if correct else 400)
        else:
            self.respond('text/event-stream', b''.join(map(serialize, STREAM)))


def run_tests(home, upstream, installer=None):
    windows_package = installer is not None and os.name == 'nt'
    local_data = home / 'Local Data'
    roaming_data = home / 'Roaming Data'
    data = home / 'XDG Data'
    config = home / 'XDG Config'
    program_dir = home / 'Programs/ClaudeThinkingTranslation'
    env = {**os.environ, 'HOME': str(home), 'USERPROFILE': str(home), 'LOCALAPPDATA': str(local_data),
           'APPDATA': str(roaming_data), 'XDG_DATA_HOME': str(data), 'XDG_CONFIG_HOME': str(config)}

    def run(*args, check=True):
        if installer and args[0] == 'install':
            if windows_package:
                return subprocess.run([installer, '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', f'/DIR={program_dir}',
                                       f'/LOG={home / "setup.log"}'], env=env, check=check, timeout=180)
            return subprocess.run([installer], env=env, check=check, timeout=120)
        if windows_package and args == ('uninstall',):
            uninstaller, = program_dir.glob('unins*.exe')
            result = subprocess.run([uninstaller, '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', f'/LOG={home / "uninstall.log"}'],
                                    env=env, check=check, timeout=60)
            # Inno may return from its original process while the copy in %TEMP% is finishing.
            for _ in range(100):
                if not runtime.exists() and not uninstaller.exists():
                    break
                time.sleep(0.1)
            return result
        argv = [python, '-X', 'utf8', runtime / 'install.py'] if installer else [sys.executable, '-X', 'utf8', SOURCE / 'install.py']
        return subprocess.run([*argv, *args], env=env, check=check)

    def post(endpoint, body=None):
        with closing(HTTPConnection('127.0.0.1', port, timeout=20)) as connection:
            connection.request('POST', endpoint, body=json.dumps(body or {}), headers=AUTH)
            response = connection.getresponse()
            assert response.status == 200, response.read()
            return [json.loads(line[6:]) for line in response if line.startswith(b'data: ')]

    def panel(action=None, request_origin=None, token=None, **headers):
        with closing(HTTPConnection('127.0.0.1', port, timeout=20)) as connection:
            if action is None:
                connection.request('GET', '/_panel', headers=headers)
            else:
                connection.request('POST', '/_panel', urlencode({'csrf': token or csrf, 'action': action}),
                                   {'Origin': request_origin or origin('127.0.0.1', port), 'Content-Type': 'application/x-www-form-urlencoded', **headers})
            response = connection.getresponse()
            if response.status == 200:
                assert response.getheader('Referrer-Policy') == 'same-origin'
            return response.status, response.read().decode('utf-8')

    mac = sys.platform == 'darwin'
    app_data = local_data if os.name == 'nt' else home / 'Library/Application Support' if mac else config
    library = app_data / 'Claude-3p/configLibrary'
    library.mkdir(parents=True)
    profile_id = 'aa322685-7146-4094-84a0-8742a2cc02ab'
    (library / '_meta.json').write_text(json.dumps({'appliedId': profile_id}), encoding='utf-8')
    path = library / f'{profile_id}.json'
    previous = {'inferenceProvider': 'gateway', 'inferenceGatewayBaseUrl': f'{upstream}/claude-desktop', 'unrelated': True}
    path.write_text(json.dumps(previous), encoding='utf-8')
    cc = home / '.cc-switch'
    cc.mkdir()
    with sqlite3.connect(cc / 'cc-switch.db') as db:
        db.execute('CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT)')
        db.execute('INSERT INTO settings VALUES (?, ?)', ('claude_desktop_gateway_token', TOKEN))
    db.close()
    db_before = (cc / 'cc-switch.db').read_bytes()
    runtime = (app_data if os.name == 'nt' or mac else data) / 'claude-thinking-translation'
    assert not runtime.exists()
    python = runtime / ('venv/python.exe' if windows_package else 'venv/Scripts/python.exe' if os.name == 'nt' else 'venv/bin/python')
    browser_log = home / 'opened-panel.txt'
    if installer and not windows_package:
        fake_browser = home / 'browser'
        fake_browser.write_text('#!/bin/sh\nprintf "%s" "$1" > "$CTT_BROWSER_LOG"\n', encoding='utf-8')
        fake_browser.chmod(0o755)
        env.update(BROWSER=str(fake_browser), DISPLAY=':0', CTT_BROWSER_LOG=str(browser_log))

    try:
        run('install', '--engine', 'argos', '--no-open')
        port = service_port(runtime)
        assert port > 0 and port != LEGACY_PORT
        if installer:
            assert (runtime / '.installed-by-package').is_file()
            if not windows_package:
                assert browser_log.read_text() == origin('127.0.0.1', port) + '/_panel'
        run('check')
        assert json.loads(path.read_text(encoding='utf-8')) == previous
        assert not (runtime / 'cli.json').exists()
        if os.name == 'nt':
            assert list(roaming_data.glob('**/Claude Thinking Translation.lnk'))
        elif mac:
            shortcuts = list((home / 'Applications').glob('*.webloc'))
            assert len(shortcuts) == 1
            assert plistlib.loads(shortcuts[0].read_bytes())['URL'] == origin('127.0.0.1', port) + '/_panel'
        else:
            shortcut = data / 'applications/claude-thinking-translation.desktop'
            assert 'install.py" panel' in shortcut.read_text(encoding='utf-8')
        status, html = panel()
        assert status == 200 and '直连 CC Switch' in html and '直连当前供应商' in html
        csrf = re.search(r'name="csrf" value="([^"]+)"', html)[1]
        assert panel(Host='untrusted.example')[0] == 403
        assert panel('desktop-on', request_origin='https://untrusted.example')[0] == 403
        assert panel('desktop-on', token='wrong')[0] == 403
        assert panel('uninstall')[0] == 400
        assert json.loads(path.read_text(encoding='utf-8')) == previous
        with closing(HTTPConnection('127.0.0.1', port, timeout=5)) as connection:
            connection.request('POST', '/_shutdown')
            response = connection.getresponse()
            assert response.status == 403
            response.read()

        status, html = panel('desktop-on')
        assert status == 200 and '已连接离线翻译' in html
        assert json.loads(path.read_text(encoding='utf-8'))['inferenceGatewayBaseUrl'] == desktop_url('127.0.0.1', port)
        if windows_package:
            assert run('prepare-uninstall', check=False).returncode != 0
        else:
            assert run('uninstall', check=False).returncode != 0
        assert panel('cli-on')[0] == 200
        code = '''import sys, json, gateway
gateway.os.execv = lambda exe, args: print(json.loads(args[2])['env']['ANTHROPIC_BASE_URL'])
def fake_call(args):
    gateway.os.execv(None, args)
    return 0
gateway.subprocess.call = fake_call
gateway.launch_cli(['--model', 'deepseek-v4-1-flash-261017'])
'''
        binary = home / '.local/bin' / ('claude.exe' if os.name == 'nt' else 'claude')
        binary.parent.mkdir(parents=True)
        binary.touch()
        settings = home / '.claude/settings.json'
        settings.parent.mkdir()
        settings.write_text(json.dumps({'env': {'ANTHROPIC_BASE_URL': upstream, 'ANTHROPIC_AUTH_TOKEN': TOKEN,
                                                 'ANTHROPIC_MODEL': 'deepseek-v4-1-flash-261017'}}), encoding='utf-8')
        cli_url = subprocess.check_output([python, '-X', 'utf8', '-c', code], cwd=runtime, env=env, text=True).strip()
        expected_prefix = origin('127.0.0.1', port) + '/cli/'
        assert cli_url.startswith(expected_prefix)
        ticket = cli_url.removeprefix(expected_prefix)

        for prefix, mode in (('/claude-desktop', 'desktop'), ('/cli/' + ticket, 'cli')):
            endpoint = prefix + '/v1/messages'
            events = post(endpoint)
            translated = ''.join(e['delta']['thinking'] for e in events if e.get('delta', {}).get('type') == 'thinking_delta')
            assert re.search(r'[\u3400-\u9fff]', translated)
            assert TOOL in [e.get('content_block') for e in events]
            assert any(e.get('delta', {}).get('signature') == ORIGINAL['signature'] for e in events)
            replay = {'messages': [{'role': 'assistant', 'content': [{**ORIGINAL, 'thinking': translated}, TOOL]}]}
            assert post(endpoint, replay) == STREAM[-1:]
            assert panel(mode + '-off')[0] == 200
            assert post(endpoint) == STREAM
            assert post(endpoint, replay) == STREAM[-1:]
            assert panel(mode + '-direct')[0] == 200

        assert json.loads(path.read_text(encoding='utf-8')) == previous
        assert (cc / 'cc-switch.db').read_bytes() == db_before
        subprocess.run([python, '-X', 'utf8', '-c', 'import install; install.stop(); install.start()'],
                       cwd=runtime, env=env, check=True)
        assert service_port(runtime) == port and panel()[0] == 200
    finally:
        try:
            if (runtime / 'service.key').is_file():
                run('desktop-direct', check=False)
                run('uninstall')
            assert not runtime.exists()
        finally:
            if windows_package:
                if sys.exc_info()[0] is not None:
                    for log in (home / 'setup.log', home / 'uninstall.log'):
                        if log.is_file():
                            print(log.read_text(encoding='utf-8-sig', errors='replace')[-18000:])
                path.unlink(missing_ok=True)
                (library / '_meta.json').unlink(missing_ok=True)
                library.rmdir()
                try:
                    library.parent.rmdir()
                except OSError:
                    pass
    assert not list(home.glob('**/claude-thinking-translation.desktop'))
    assert not list(home.glob('**/claude-thinking-translation.lnk'))
    assert not list(home.glob('**/Claude Thinking Translation.lnk'))
    print('Fresh install, offline translation, Desktop and CLI tool replay, restore, and uninstall passed.')


if __name__ == '__main__':
    installer = Path(sys.argv[1]).resolve(strict=True) if len(sys.argv) > 1 else None
    # Keep the old hard-coded port occupied throughout a fresh install.
    with (tempfile.TemporaryDirectory(prefix='ctt-test-') as temp, ExitStack() as stack,
          ThreadingHTTPServer(('127.0.0.1', 0), Upstream) as provider):
        try:
            stack.enter_context(ThreadingHTTPServer(('127.0.0.1', LEGACY_PORT), BaseHTTPRequestHandler))
        except OSError as error:
            if error.errno != EADDRINUSE:
                raise
        Thread(target=provider.serve_forever, daemon=True).start()
        try:
            run_tests(Path(temp), f'http://127.0.0.1:{provider.server_port}', installer)
        finally:
            provider.shutdown()
