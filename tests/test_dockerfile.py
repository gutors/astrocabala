import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent


def _dockerfile_copy_sources(dockerfile_path):
    sources = []
    for raw_line in dockerfile_path.read_text(encoding='utf-8').splitlines():
        line = raw_line.strip()
        if not line or line.startswith('#'):
            continue
        match = re.match(r'^COPY\s+(.+)$', line, flags=re.IGNORECASE)
        if not match:
            continue
        parts = match.group(1).split()
        # Ignore flags like --from=... or --chown=...
        args = [part for part in parts if not part.startswith('--')]
        if len(args) >= 2:
            sources.extend(args[:-1])
    return sources


class DockerfileRuntimeAssetsTests(unittest.TestCase):
    def test_dockerfile_copies_all_root_json_dictionaries(self):
        copied = set(_dockerfile_copy_sources(REPO_ROOT / 'Dockerfile'))
        expected_json = sorted(path.name for path in REPO_ROOT.glob('*.json'))

        if '*.json' in copied:
            return

        missing = [name for name in expected_json if name not in copied]
        self.assertEqual(
            missing,
            [],
            f'Arquivos JSON usados em runtime ausentes no Dockerfile: {missing}',
        )

    def test_map_edit_context_works_with_only_dockerfile_assets(self):
        copied = _dockerfile_copy_sources(REPO_ROOT / 'Dockerfile')

        with tempfile.TemporaryDirectory() as tmp:
            app_dir = Path(tmp)
            for source in copied:
                if '*' in source:
                    for matched in REPO_ROOT.glob(source):
                        if matched.is_file():
                            shutil.copy2(matched, app_dir / matched.name)
                else:
                    src = REPO_ROOT / source
                    if src.is_dir():
                        shutil.copytree(
                            src,
                            app_dir / src.name,
                            ignore=shutil.ignore_patterns('__pycache__', '*.pyc'),
                        )
                    elif src.is_file():
                        shutil.copy2(src, app_dir / src.name)

            probe = (
                'from portal.domain import default_elements_notes, default_point_comment, tikun_for_sign\n'
                'points = {\n'
                '    "sun": {"sign": "aries", "retrograde": False},\n'
                '    "moon": {"sign": "taurus", "retrograde": False},\n'
                '    "ascendant": {"sign": "gemini", "retrograde": False},\n'
                '}\n'
                'notes = default_elements_notes(points)\n'
                'comment = default_point_comment("sun", "aries", gender="female")\n'
                'tikun = tikun_for_sign("aries")\n'
                'assert notes and comment and tikun\n'
            )
            result = subprocess.run(
                [sys.executable, '-c', probe],
                cwd=app_dir,
                env={'PYTHONPATH': str(app_dir)},
                capture_output=True,
                text=True,
            )
            self.assertEqual(
                result.returncode,
                0,
                f'Falha ao carregar dicionários apenas com arquivos copiados pelo Dockerfile:\n{result.stderr}',
            )

    def test_dockerfile_installs_ffmpeg_for_audio_transcoding(self):
        dockerfile = (REPO_ROOT / 'Dockerfile').read_text(encoding='utf-8')
        self.assertRegex(dockerfile, r'\bffmpeg\b')


if __name__ == '__main__':
    unittest.main()
