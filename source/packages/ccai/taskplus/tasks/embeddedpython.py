"""
.. module:: shellscript
    :platform: Darwin, Linux, Unix, Windows
    :synopsis: A module that provides the EmbeddedPython task class which implements
               the execution of inline python based tasks in a workpacket.

.. moduleauthor:: Myron Walker <myron.walker@gmail.com>
"""

__author__ = "Myron Walker"
__copyright__ = "Copyright 2025, Code Craft AI LLC"
__credits__ = []


from typing import Any, Dict, List, Optional

import os

from ccai.taskplus.model.task import Task

class EmbeddedPython(Task):
    """
        A task class that is used to setup the running of an embedded python script
        in the context of the automation worker.
    """

    def __init__(self, ordinal: str, label: str, task_info: dict, logger):
        super(EmbeddedPython, self).__init__(ordinal, label, task_info, logger)
        self._script = task_info["script"]
        return

    @property
    def script(self) -> List[str]:
        return self._script

    def perform_task(self, environment: Dict[str, str], parameters: Optional[Dict[str, Any]], flowstate: Dict[str, Any]) -> int:

        script_content = os.linesep.join(self._script)

        exit_status = 0

        # Execute the inline python script in a single namespace that holds the module globals
        # and the task arguments.  Separate globals and locals dictionaries would run the script
        # like a class body, so functions defined by the script could not see its own imports
        # and variables.
        script_namespace = dict(globals())
        script_namespace["self"] = self
        script_namespace["environment"] = environment
        script_namespace["parameters"] = parameters
        script_namespace["flowstate"] = flowstate

        try:
            script_code = compile(script_content, "<embedded-python %s>" % self._label, "exec")
            exec(script_code, script_namespace)
        except SystemExit as sexit:
            # A workflow step is the application boundary for its script: 'sys.exit()' ends the
            # script, never the process hosting the workflow.  No code or 0 is success, a non-zero
            # code is the task's exit status and a message is a failure (exit status 1) that is
            # recorded in the task log, as the interpreter would print it.  ConfigurationError and
            # SemanticError are not SystemExit and keep propagating.
            exit_code = sexit.code
            if exit_code is None or exit_code == 0:
                exit_status = 0
            elif isinstance(exit_code, int):
                exit_status = int(exit_code)
                self._logger.error("The embedded python script of task %r (%s) exited with status %d." % (
                    self._label, self._ordinal, exit_code))
            else:
                exit_status = 1
                self._logger.error("The embedded python script of task %r (%s) exited with: %s" % (
                    self._label, self._ordinal, exit_code))
        except Exception:
            # The task reports a failing script through its exit status; log the traceback so
            # the cause of the failure is visible in the task log.
            self._logger.exception("The embedded python script of task %r (%s) failed." % (self._label, self._ordinal))
            exit_status = 1

        return exit_status
