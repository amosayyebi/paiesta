"""Provision an independent, loopback-only SearXNG container."""
import json
import secrets
import shutil
import subprocess
import time
import urllib.request


SEARCH_URL = 'http://127.0.0.1:8888'


def ready():
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(SEARCH_URL + '/search?q=paiesta&format=json&engines=none', timeout=2) as response:
            return isinstance(json.load(response).get('results'), list)
    except (OSError, ValueError, AttributeError):
        return False


def provision(root):
    if ready():
        print('Using existing local SearXNG.', flush=True)
        return 'existing'
    docker = shutil.which('docker')
    if not docker:
        raise RuntimeError('Install and start Docker with Linux containers, then retry, or use --skip-search.')
    subprocess.run([docker, 'info', '--format', '{{.OSType}}'], check=True, timeout=30)
    directory = root / 'search-config'
    directory.mkdir()
    settings = {'use_default_settings': True,
                'server': {'secret_key': secrets.token_urlsafe(48), 'limiter': False},
                'search': {'formats': ['html', 'json']}}
    (directory / 'settings.yml').write_text(json.dumps(settings), encoding='utf-8')
    image = 'docker.io/searxng/searxng:latest'
    subprocess.run([docker, 'pull', image], check=True, timeout=900)
    container = subprocess.check_output([
        docker, 'run', '--detach', '--restart', 'unless-stopped',
        '--publish', '127.0.0.1:8888:8080',
        '--mount', f'type=bind,source={directory},target=/etc/searxng', image
    ], text=True, timeout=60).strip()
    (directory / 'container-id.txt').write_text(container + '\n', encoding='ascii')
    for attempt in range(30):
        if ready():
            return 'container'
        time.sleep(2)
    raise RuntimeError(f'SearXNG started but its JSON API is not ready. Check docker logs {container}.')
