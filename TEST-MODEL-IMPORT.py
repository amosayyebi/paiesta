import configparser
import json
import tempfile
import unittest
from pathlib import Path

import install_core


class ModelImportTests(unittest.TestCase):
    def test_all_models_are_registered_even_when_preset_section_exists_without_catalog(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            source = base / 'source'
            (source / 'first').mkdir(parents=True)
            (source / 'second').mkdir(parents=True)
            for relative in ('first/model.gguf', 'second/model.gguf'):
                (source / relative).write_bytes(b'GGUF' + b'\0' * 32)

            models = base / 'models'
            models.mkdir()
            preset = configparser.ConfigParser(interpolation=None, inline_comment_prefixes=(';', '#'))
            preset.add_section('PresetModel')
            preset.set('PresetModel', 'model', 'C:/old/model.gguf')
            config = {
                'model': 'paiesta-local/not-imported',
                'providers': {'paiesta-local': {'models': {}}},
                'mcp': {'servers': {}},
            }
            options = {'ctx_size': 4096, 'ngl': 0, 'threads': 4}

            files = install_core.model_files(source)
            selected, selected_path = install_core.import_models(source, files, models, preset, config, options)

            self.assertEqual(len(files), 2)
            self.assertEqual(len(preset.sections()), 2)
            self.assertEqual(len(config['providers']['paiesta-local']['models']), 2)
            self.assertEqual(len(list(models.rglob('*.gguf'))), 2)

            ini_path = models / 'models.ini'
            with ini_path.open('w', encoding='utf-8') as stream:
                preset.write(stream)
            opencode_dir = base / '.opencode'
            opencode_dir.mkdir()
            (opencode_dir / 'opencode.json').write_text(json.dumps(config), encoding='utf-8')
            final_config, available = install_core.configure(base, models)
            self.assertEqual(len(available), 2)
            self.assertEqual(set(available), set(final_config['providers']['paiesta-local']['models']))
            final_ini = configparser.ConfigParser(interpolation=None)
            final_ini.read(ini_path, encoding='utf-8')
            startup_after_configure = [n for n in available if final_ini.getint(n, 'load-on-startup', fallback=0)]
            self.assertEqual(startup_after_configure, [selected])
            self.assertEqual(config['model'], 'paiesta-local/' + selected)
            self.assertTrue(selected_path.is_file())
            startup = [name for name in preset.sections() if preset.getint(name, 'load-on-startup', fallback=0)]
            self.assertEqual(startup, [selected])


if __name__ == '__main__':
    unittest.main(verbosity=2)
