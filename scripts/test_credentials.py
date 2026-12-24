import io
import secrets
import sys
import unittest
from unittest.mock import patch
from scripts import credentials as cred, instances as cli


class CredentialTests(unittest.TestCase):
    def test_scope(self):
        c = dict(project='ac8-test-123456789012')
        args = cli.parser().parse_args(['secret','set','test','APP_TOKEN'])
        with patch.object(sys.stdin,'isatty',return_value=True), patch.object(
                cred.getpass,'getpass',return_value='fixture-secret'), patch.object(cred,'keychain') as kc:
            cred.handle(c,args,lambda _: None)
            kc.assert_called_once_with('set',c['project'],'APP_TOKEN',b'fixture-secret')
            self.assertNotIn('fixture-secret',str(c))
            run = cli.parser().parse_args(['secret','run','test','APP_TOKEN','--','true'])
            self.assertEqual(run.command,['true'])
            with self.assertRaises(ValueError):
                cred.handle(dict(project='other'),run,None)
            args.operation='remove'
            cred.handle(c,args,lambda _: None)
            self.assertEqual(c['secret_names'],[])

    def test_redaction(self):
        with patch.object(cred.sp,'run') as run, patch.object(sys,'stdout') as stdout:
            stdout.buffer=io.BytesIO()
            run.return_value.stdout=b'abc123'
            run.return_value.returncode=0
            cred.inject('fixture',{'TOKEN':'abc123'},['true'])
            self.assertNotIn('abc123',str(run.call_args.args))
            self.assertEqual(stdout.buffer.getvalue(),b'[REDACTED]')

    @unittest.skipUnless(sys.platform=='darwin','macOS only')
    def test_temporary_keychain(self):
        project='ac8-qa-'+secrets.token_hex(6)
        value=secrets.token_hex(20).encode()
        cred.keychain('set',project,'TEST_TOKEN',value)
        try:
            self.assertTrue(cred.keychain('read',project,'TEST_TOKEN')==value)
        finally:
            cred.keychain('remove',project,'TEST_TOKEN')
