import hashlib
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

root = Path(__file__).resolve().parent
parent = root.parent
output = parent / 'dist' / 'paiesta-mobile-3.0.0-source.zip'
output.parent.mkdir(exist_ok=True)
prefix = 'paiesta-mobile-3.0.0/'
excluded = {'node_modules', 'mobile-qa-data', '.gradle', 'build', '.idea', 'xcuserdata', '.git', '__pycache__', 'DerivedData'}

with ZipFile(output, 'w', ZIP_DEFLATED, compresslevel=9) as archive:
    for item in sorted(root.rglob('*')):
        relative = item.relative_to(root)
        if not item.is_file() or excluded.intersection(relative.parts):
            continue
        if item.suffix.lower() in {'.key', '.pem', '.jks', '.keystore', '.apk', '.ipa', '.aab', '.log', '.sqlite', '.sqlite3'} or item.name.startswith('.env') or item.name == 'local.properties':
            continue
        archive.write(item, prefix + relative.as_posix())
    for name in ['LICENSE.md', 'LICENSING-POLICY.md']:
        archive.write(parent / name, prefix + name)
    archive.write(parent / 'deploy' / 'README.md', prefix + 'SERVER-DEPLOYMENT.md')
    for dependency in ['react', 'react-dom', 'scheduler', '@capacitor/core', '@capacitor/android', '@capacitor/ios', '@capacitor/clipboard', '@capacitor/cli']:
        license_file = root / 'node_modules' / dependency / 'LICENSE'
        if license_file.is_file():
            archive.write(license_file, prefix + 'third-party-licenses/' + dependency.replace('/', '-') + '.txt')

with ZipFile(output) as archive:
    assert archive.testzip() is None
    required = ['package-lock.json', 'android/gradle/wrapper/gradle-wrapper.jar', 'ios/App/App.xcodeproj/project.pbxproj', 'dist/index.html']
    for item in required:
        assert prefix + item in archive.namelist(), item
digest = hashlib.file_digest(output.open('rb'), 'sha256').hexdigest()
output.with_suffix('.zip.sha256').write_text(f'{digest}  {output.name}\n', encoding='ascii')
print(f'{output} ({output.stat().st_size:,} bytes)')
print(f'SHA256: {digest}')
