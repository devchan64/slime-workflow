"""Install the job-local adapter only in Hermes' managed-worker interpreter.

The hook delays importing run_agent until Hermes loads it after freezing policy.
"""
import importlib.abc
import importlib.machinery
import os
import sys


PYTHON_MODULE_OPTION = '-m'
MANAGED_WORKER_MODULE = 'agent.managed_worker'
HERMES_AGENT_MODULE = 'run_agent'
LIVE_CONTROL_DIRECTORY = '/control/live'


def is_managed_worker(argv):
    return any(
        value == PYTHON_MODULE_OPTION and index + 1 < len(argv) and argv[index + 1] == MANAGED_WORKER_MODULE
        for index, value in enumerate(argv)
    )


class AgentLoader(importlib.abc.Loader):
    def __init__(self, delegate):
        self.delegate = delegate

    def create_module(self, spec):
        method = getattr(self.delegate, 'create_module', None)
        return method(spec) if method else None

    def exec_module(self, module):
        self.delegate.exec_module(module)
        from live_instruction_worker_adapter import install_on_agent_class
        install_on_agent_class(module.AIAgent)


class AgentFinder(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname != HERMES_AGENT_MODULE:
            return None
        spec = importlib.machinery.PathFinder.find_spec(fullname, path)
        if spec and spec.loader:
            spec.loader = AgentLoader(spec.loader)
        return spec


if is_managed_worker(getattr(sys, 'orig_argv', [])) and os.path.isdir(LIVE_CONTROL_DIRECTORY):
    sys.meta_path.insert(0, AgentFinder())
