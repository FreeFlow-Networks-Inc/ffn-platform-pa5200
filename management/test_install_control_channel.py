"""install-control-channel.py has to write a configuration the plane daemon starts on.

2026-10-21: it gave the port sync 150 s. The daemon allows a controller at most 110 s
(core opt/ffn_planed.py) and does not start on more, so the first restart after the
installer had run left the management plane with no control operations at all: the ports
could not be attached and the default routes were withdrawn. The appliance was corrected
by hand, the installer was not, and running it again would have brought the outage back."""
import importlib.util
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent
EXTENSION = Path('/opt/ffn-platforms/pa5200-management')
# Core's ladder: controller <= 110 < relayed peer 120 < client wait 125 < socket read 130.
# Written down here as well because the core this repository's CI pins predates the limit.
DAEMON_LIMIT = 110


def registered(**existing):
    """The MP worker's configuration once the installer has added its controllers to it."""
    spec = importlib.util.spec_from_file_location('install_control_channel', HERE / 'install-control-channel.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    worker = {'role': 'mp', 'commands': {}, **existing}
    module.register_controllers(worker, EXTENSION)
    return worker


class TimeLimits(unittest.TestCase):
    def test_no_limit_is_longer_than_the_daemon_allows(self):
        for resource, actions in registered()['timeouts'].items():
            for action, seconds in actions.items():
                with self.subTest(resource=resource, action=action):
                    self.assertIs(type(seconds), int)
                    self.assertGreaterEqual(seconds, 1)
                    self.assertLessEqual(seconds, DAEMON_LIMIT)

    def test_every_limit_is_for_a_command_the_installer_registers(self):
        # The daemon refuses a limit for anything else just as it refuses one that is too long.
        worker = registered()
        for resource, actions in worker['timeouts'].items():
            with self.subTest(resource=resource):
                self.assertLessEqual(set(actions), set(worker['commands'][resource]))

    def test_the_daemon_accepts_what_the_installer_writes(self):
        import ffn_planed
        if not hasattr(ffn_planed, 'timeouts'):
            self.skipTest('this core predates the limit')
        self.assertEqual(ffn_planed.MAX_TIMEOUT, DAEMON_LIMIT, 'the limit moved: update DAEMON_LIMIT')
        worker = registered()
        accepted = ffn_planed.timeouts(worker['timeouts'], worker['commands'])
        self.assertEqual(accepted[('ports', 'apply')], worker['timeouts']['ports']['apply'])

    def test_running_it_again_repairs_the_limit_it_wrote_before(self):
        worker = registered(timeouts={'ports': {'apply': 150}, 'default': {'status': 25}})
        self.assertLessEqual(worker['timeouts']['ports']['apply'], DAEMON_LIMIT)
        self.assertEqual(worker['timeouts']['default'], {'status': 25}, "the operator's own limits stay")


if __name__ == '__main__':
    unittest.main()
