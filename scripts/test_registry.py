import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import console, defaults, images, instances, registry


class RegistryTests(unittest.TestCase):
    def test_old_preferences(self):
        values = defaults.FACTORY.copy()
        del values['imageSource']
        for field in instances.GRAPHICS_DEFAULTS:
            del values[field]
        with tempfile.TemporaryDirectory() as root, patch.object(instances,'HOME',Path(root)):
            (Path(root)/'console-defaults.json').write_text(json.dumps(values))
            self.assertEqual(defaults.read()['imageSource'],'local')
            self.assertEqual(defaults.read()['fps'],'30')

    def test_graphics(self):
        settings = dict(threads='1',fps='24',graphics='software')
        args = defaults.creation_args(settings)
        for key,value in settings.items():
            self.assertEqual(args[args.index('--'+key)+1],value)
        for bad in [dict(threads='0'),dict(fps='121'),dict(graphics='other'),dict(fps=30)]:
            with self.assertRaises(ValueError):
                defaults.creation_args(bad)

    def test_untrusted_template(self):
        for template in ['custom','../full','base:latest']:
            with self.assertRaises(ValueError):
                registry.reference('1.2.0',template)

    @patch.object(registry.sp,'run')
    @patch.object(registry.sp,'check_output')
    def test_release_labels(self, inspect, run):
        labels = {'io.aicage.software':'base','io.aicage.distribution':'public',
                  'org.opencontainers.image.version':'1.2.0'}
        metadata = json.dumps([dict(Config=dict(Labels=labels),Id='immutable',Os='linux',
                                    RepoDigests=['ghcr.io/whtkim/ai-cage@sha256:123'])])
        inspect.side_effect = [metadata,metadata,'derived']
        stages = []
        with self.assertRaises(ValueError):
            registry.prepare('1.2.0','developer','ghcr',stages.append)
        run.assert_called_once()
        self.assertEqual(registry.prepare('1.2.0','base','ghcr',stages.append),'derived')
        self.assertIn('graphics', run.call_args_list[-2].args[0])
        self.assertEqual(stages[:2],['pull','verify'])

    @patch.object(instances,'task')
    @patch.object(images,'inventory')
    def test_offline_image_change(self, inventory, task):
        inventory.return_value=[dict(role='current',id='old')]
        c=dict(project='abc')
        with self.assertRaises(ValueError):
            images.change(c,dict(operation='pull',current='stale'))
        task.assert_not_called()
        images.change(c,dict(operation='derive',current='old'))
        task.assert_called_once_with(c,'prepare-image',CONFIRM='abc',AC_IMAGE_SOURCE='native',AC_PREVIOUS_ID='old')

    def test_build_stages(self):
        progress=console.StartupProgress('abc','start')
        progress.consume('aicage-stage:pull')
        self.assertEqual(progress.snapshot()['stage'],'拉取桌面镜像')
        progress.consume('aicage-stage:build')
        progress.consume('#16 [public  5/22] RUN build')
        self.assertEqual(progress.snapshot()['buildStep'],'5/22')
        progress.consume('#22 [native 3/6] RUN install')
        self.assertEqual(progress.snapshot()['buildStep'],'3/6')

    def test_layout(self):
        with tempfile.TemporaryDirectory() as temp:
            dest=Path(temp)/'Desktop'
            dest.mkdir()
            layout=Path(temp)/'layout'
            layout.write_text('configs:\n  icons:\n    "other": {row: 5, col: 0}\n')
            apps=['google-chrome','code','xfce4-terminal','claude','chatgpt','antigravity']
            for app in apps:
                (dest/(app+'.desktop')).touch()
            script=instances.ROOT/'desktop/root/usr/local/share/aicage/layout.py'
            for _ in range(2):
                subprocess.run(['python3',script,layout,dest],check=True)
            text=layout.read_text()
            self.assertEqual(text.count('.desktop'),6)
            self.assertIn('"other": {row: 5, col: 0}',text)
            self.assertIn('claude.desktop": {row: 0, col: 1}',text)
            self.assertIn('antigravity.desktop": {row: 2, col: 1}',text)
            self.assertIn('xfce4-terminal.desktop": {row: 3, col: 0}',text)
            layout.write_text('configs:\n  icons:\n'
                              f'    "{dest}/claude.desktop":\n      row: 4\n      col: 0\n'
                              '    "other":\n      row: 5\n      col: 0\n')
            subprocess.run(['python3',script,layout,dest],check=True)
            self.assertIn('claude.desktop": {row: 0, col: 1}',layout.read_text())
            self.assertIn('"other": {row: 5, col: 0}',layout.read_text())
