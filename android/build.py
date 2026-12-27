"""Build with the Android SDK tools and JDK only. No IDE or network needed."""
from pathlib import Path
import argparse
import os
import subprocess
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent


def run(*args):
    subprocess.run([str(x) for x in args], check=True, cwd=HERE)


def java_tool(name):
    program = name + ('.exe' if os.name == 'nt' else '')
    if os.environ.get('JAVA_HOME'):
        return Path(os.environ['JAVA_HOME']) / 'bin' / program
    return program


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sdk', default=os.getenv('ANDROID_HOME') or os.getenv('ANDROID_SDK_ROOT'))
    parser.add_argument('--tools', help='Path to Android build-tools/35.0.0')
    parser.add_argument('--platform', help='Path to platforms/android-35/android.jar')
    parser.add_argument('--release', action='store_true', help='Sign with SOUNDTRACK_KEYSTORE and SOUNDTRACK_STORE_PASS')
    args = parser.parse_args()
    if not args.sdk and not (args.tools and args.platform):
        parser.error('Specify ANDROID_HOME, --sdk or both --tools and --platform')
    sdk = Path(args.sdk or '.')
    tools = Path(args.tools or sdk / 'build-tools' / '35.0.0').resolve()
    platform = Path(args.platform or sdk / 'platforms' / 'android-35' / 'android.jar').resolve()
    exe = '.exe' if os.name == 'nt' else ''
    aapt, align = (tools / (name + exe) for name in ('aapt2', 'zipalign'))
    d8, signer = tools / 'lib' / 'd8.jar', tools / 'lib' / 'apksigner.jar'
    lambdas = tools / 'core-lambda-stubs.jar'
    for f in [aapt, align, platform, signer, d8, lambdas]:
        if not f.is_file():
            parser.error('Missing SDK component: ' + str(f))
    out = HERE / 'build'
    out.mkdir(exist_ok=True)
    if args.release:
        if not os.getenv('SOUNDTRACK_KEYSTORE') or not os.getenv('SOUNDTRACK_STORE_PASS'):
            parser.error('Provide release signing variables, see README.md')
        key = Path(os.environ['SOUNDTRACK_KEYSTORE']).resolve()
        if not key.is_file() or key.is_relative_to(HERE.parent):
            parser.error('Use an existing keystore outside the source tree')
        password = 'env:SOUNDTRACK_STORE_PASS'
        alias = os.getenv('SOUNDTRACK_KEY_ALIAS', 'soundtrack')
        apk = out / 'Soundtrack-Android.apk'
    else:
        key = out / 'debug.keystore'
        password, alias = 'pass:android', 'androiddebugkey'
        apk = out / 'Soundtrack-debug.apk'
        if not key.exists():
            run(java_tool('keytool'), '-genkeypair', '-keystore', key, '-alias', alias,
                '-storepass', 'android', '-keypass', 'android', '-keyalg', 'RSA', '-keysize', '2048',
                '-dname', 'CN=Android Debug', '-validity', '10000')
    java = java_tool('java')
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        base = Path(tmp)
        classes, res, dex = base / 'classes', base / 'res.zip', base / 'dex'
        raw, aligned, signed = (base / (stage + '.apk') for stage in ('raw', 'aligned', 'signed'))
        classes.mkdir()
        dex.mkdir()
        run(aapt, 'compile', '--dir', HERE / 'res', '-o', res)
        run(aapt, 'link', '-o', raw, '-I', platform, '--manifest', HERE / 'AndroidManifest.xml',
            '--java', base, '--min-sdk-version', 26, '--target-sdk-version', 35, res)
        sources = sorted((HERE / 'src').rglob('*.java')) + sorted(base.rglob('R.java'))
        run(java_tool('javac'), '-J-Dfile.encoding=UTF-8', '-encoding', 'UTF-8', '-source', '8', '-target', '8',
            '-bootclasspath', os.pathsep.join(map(str,(lambdas, platform))), '-d', classes, *sources)
        jar = base / 'classes.jar'
        run(java_tool('jar'), 'cf', jar, '-C', classes, '.')
        run(java, '-cp', d8, 'com.android.tools.r8.D8', '--release', '--min-api', 26,
            '--lib', platform, '--output', dex, jar)
        with ZipFile(raw, 'a', ZIP_DEFLATED) as z:
            for f in sorted(dex.glob('classes*.dex')):
                z.write(f, f.name)
        run(align, '-p', '-f', 4, raw, aligned)
        run(java, '-jar', signer, 'sign', '--ks', key, '--ks-key-alias', alias,
            '--ks-pass', password, '--v4-signing-enabled', 'false', '--out', signed, aligned)
        run(java, '-jar', signer, 'verify', '--verbose', '--print-certs', signed)
        run(align, '-c', '-p', 4, signed)
        with ZipFile(signed) as z:
            assert 'classes.dex' in z.namelist() and not z.testzip()
        signed.replace(apk)
    print(apk, apk.stat().st_size, 'bytes')


if __name__ == '__main__':
    main()
