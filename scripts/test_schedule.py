import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from scripts import console


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 24, 18, tzinfo=timezone.utc)
        self.plan = dict(enabled=True, at='02:00', keep=1)
        self.c = dict(project='lab', network='direct', has_started=True,
                      desktop=dict(timezone='Asia/Shanghai'), schedule=self.plan)
        self.enterContext(patch.object(console.core, 'save'))
        self.services = self.enterContext(patch.object(console.core, 'services', return_value={}))
        self.backup = self.enterContext(patch.object(console, 'backup_action'))
        self.history = self.enterContext(patch.object(console, 'history', return_value=[]))
        self.remove = self.enterContext(patch.object(console.shutil, 'rmtree'))

    def test_local_day(self):
        self.assertEqual(console.due_day(self.c,self.now), '2026-12-25')
        self.assertIsNone(console.due_day(self.c,self.now.replace(hour=17)))
        self.assertIsNone(console.due_day(self.c | dict(removed=True),self.now))

    def test_defer_and_deduplicate(self):
        self.services.return_value={'lab':{'desktop':'running'}}
        console.run_due(self.c,self.now)
        self.assertEqual(self.plan['events'][0]['state'],'waiting')
        self.backup.assert_not_called()
        self.services.return_value={}
        self.history.side_effect=[[],[dict(id='new',auto_day='2026-12-25')]]
        console.run_due(self.c,self.now)
        console.run_due(self.c,self.now)
        self.backup.assert_called_once()
        self.assertEqual(self.plan['events'][0]['state'],'ok')

    def test_first_start_does_not_consume_daily_backup(self):
        self.c['has_started']=False
        console.run_due(self.c,self.now)
        self.services.assert_not_called()
        self.history.assert_not_called()
        self.backup.assert_not_called()
        self.assertNotIn('events',self.plan)
        self.assertNotIn('done',self.plan)
        self.c['has_started']=True
        self.history.side_effect=[[],[dict(id='new',auto_day='2026-12-25')]]
        console.run_due(self.c,self.now)
        self.backup.assert_called_once()
        self.assertEqual(self.plan['done'],'2026-12-25')

    def test_manual_retained(self):
        self.history.return_value=[dict(id='new',auto_day='2026-12-25'),
                                   dict(id='manual',auto_day=None),dict(id='old',auto_day='2026-12-24')]
        with patch.object(console,'backup_path',return_value='old') as path:
            console.run_due(self.c,self.now)
            path.assert_called_once_with(self.c,'old')
        self.remove.assert_called_once_with('old')
        self.backup.assert_not_called()

    def test_failure_preserves_previous(self):
        self.backup.side_effect=ValueError('test')
        console.run_due(self.c,self.now)
        console.run_due(self.c,self.now)
        self.assertEqual(self.plan['events'][0]['state'],'error')
        self.backup.assert_called_once()
        self.remove.assert_not_called()

    def test_plan_bounds(self):
        for change in (dict(keep=0),dict(keep=True),dict(keep=91),dict(at='24:00')):
            with self.assertRaises(ValueError):
                console.set_schedule(self.c,self.plan | change)
