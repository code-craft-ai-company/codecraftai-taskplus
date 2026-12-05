"""Tests for the :class:`EmbeddedPython` task class."""

from typing import Any, Dict, List

import logging

from ccai.testbase import verification

from ccai.taskplus.model.flowengine import FlowEngine
from ccai.taskplus.model.task import Task
from ccai.taskplus.model.workflow import Workflow
from ccai.taskplus.tasks.embeddedpython import EmbeddedPython


def _make_logger() -> logging.Logger:
    rtnval = logging.getLogger("test")
    return rtnval


# ---------------------------------------------------------------------------
# Construction
# ---------------------------------------------------------------------------


def test_construct_stores_script_property() -> None:
    """Constructing :class:`EmbeddedPython` stores the ``script`` from ``task_info``."""

    script_lines: List[str] = ["x = 1 + 1", "y = x + 2"]
    task_info: Dict[str, Any] = {"script": script_lines}
    task = EmbeddedPython(ordinal="0001", label="py", task_info=task_info, logger=_make_logger())

    stored_script = task.script

    verification.assert_equal(stored_script, script_lines)
    return


def test_construct_is_a_task() -> None:
    """An :class:`EmbeddedPython` instance is also a :class:`Task`."""

    task = EmbeddedPython(ordinal="0001", label="py", task_info={"script": []}, logger=_make_logger())

    is_task = isinstance(task, Task)

    verification.assert_equal(is_task, True)
    return


def test_construct_missing_script_key_raises_keyerror() -> None:
    """Constructing :class:`EmbeddedPython` without a ``script`` key raises :class:`KeyError`."""

    raised = False
    try:
        EmbeddedPython(ordinal="0001", label="py", task_info={}, logger=_make_logger())
    except KeyError:
        raised = True

    verification.assert_equal(raised, True)
    return


# ---------------------------------------------------------------------------
# perform_task
# ---------------------------------------------------------------------------


def test_perform_task_with_simple_assignment_returns_zero() -> None:
    """:py:meth:`perform_task` returns ``0`` when the inline script executes successfully."""

    task_info: Dict[str, Any] = {"script": ["x = 1 + 1"]}
    task = EmbeddedPython(ordinal="0001", label="py", task_info=task_info, logger=_make_logger())

    exit_status = task.perform_task(environment={}, parameters={}, flowstate={})

    verification.assert_equal(exit_status, 0)
    return


def test_perform_task_with_raising_script_returns_one() -> None:
    """:py:meth:`perform_task` returns ``1`` when the script raises (bare ``except`` swallows it)."""

    task_info: Dict[str, Any] = {"script": ["raise ValueError('boom')"]}
    task = EmbeddedPython(ordinal="0001", label="py", task_info=task_info, logger=_make_logger())

    exit_status = task.perform_task(environment={}, parameters={}, flowstate={})

    verification.assert_equal(exit_status, 1)
    return


def test_perform_task_with_empty_script_returns_zero() -> None:
    """:py:meth:`perform_task` returns ``0`` for an empty script list."""

    task_info: Dict[str, Any] = {"script": []}
    task = EmbeddedPython(ordinal="0001", label="py", task_info=task_info, logger=_make_logger())

    exit_status = task.perform_task(environment={}, parameters={}, flowstate={})

    verification.assert_equal(exit_status, 0)
    return


class _ListHandler(logging.Handler):
    """A logging handler that keeps the records it receives."""

    def __init__(self):
        super().__init__(level=logging.DEBUG)
        self.records: List[logging.LogRecord] = []
        return

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)
        return


def test_perform_task_function_can_use_script_level_import() -> None:
    """A function defined by the script can use the script's own imports (MYT-497)."""

    script_lines: List[str] = ["import json", "def helper():", "    return json.dumps({'a': 1})", "helper()"]
    task = EmbeddedPython(ordinal="0001", label="py", task_info={"script": script_lines}, logger=_make_logger())

    exit_status = task.perform_task(environment={}, parameters={}, flowstate={})

    verification.assert_equal(exit_status, 0)
    return


def test_perform_task_can_read_task_arguments() -> None:
    """The script can read the ``parameters`` argument and set ``flowstate`` entries."""

    script_lines: List[str] = ["flowstate['seen'] = parameters['value']"]
    task = EmbeddedPython(ordinal="0001", label="py", task_info={"script": script_lines}, logger=_make_logger())

    flowstate: Dict[str, Any] = {}
    task.perform_task(environment={}, parameters={"value": 5}, flowstate=flowstate)

    verification.assert_equal(flowstate.get("seen"), 5)
    return


def test_perform_task_with_raising_script_logs_the_error() -> None:
    """A failing script is logged at ERROR level by the task logger (MYT-497)."""

    logger = logging.getLogger("test-embeddedpython-failure")
    handler = _ListHandler()
    logger.addHandler(handler)
    try:
        task = EmbeddedPython(ordinal="0001", label="py", task_info={"script": ["1 / 0"]}, logger=logger)
        task.perform_task(environment={}, parameters={}, flowstate={})
    finally:
        logger.removeHandler(handler)

    error_records = [rec for rec in handler.records if rec.levelno >= logging.ERROR]

    verification.assert_equal(len(error_records), 1)
    return


# ---------------------------------------------------------------------------
# sys.exit() in the script (MYT-497, D29)
# ---------------------------------------------------------------------------


def _run_script_recording_errors(script_lines: List[str], logger_name: str):
    """
        Run ``script_lines`` with :meth:`EmbeddedPython.perform_task`, keeping the records
        the task logger receives; a ``SystemExit`` that escapes is returned as the status.

        :param script_lines: The script to run.
        :param logger_name: The name of the logger to give the task.

        :returns: A tuple of the exit status and the ERROR records that were logged.
    """
    logger = logging.getLogger(logger_name)
    handler = _ListHandler()
    logger.addHandler(handler)
    try:
        task = EmbeddedPython(ordinal="0001", label="py", task_info={"script": script_lines}, logger=logger)
        try:
            exit_status = task.perform_task(environment={}, parameters={}, flowstate={})
        except SystemExit:
            exit_status = "SystemExit escaped"
    finally:
        logger.removeHandler(handler)

    error_records = [rec for rec in handler.records if rec.levelno >= logging.ERROR]

    rtnval = (exit_status, error_records)
    return rtnval


def test_perform_task_sys_exit_zero_is_success_and_does_not_exit_the_process() -> None:
    """``sys.exit(0)`` and ``sys.exit()`` end the script as a success; the process keeps running."""

    for exit_call in ("sys.exit(0)", "sys.exit()"):
        exit_status, error_records = _run_script_recording_errors(
            ["import sys", exit_call, "raise RuntimeError('not reached')"], "test-embeddedpython-exit-zero")

        verification.assert_equal(exit_status, 0, exit_call)
        verification.assert_equal(len(error_records), 0, exit_call)
    return


def test_perform_task_sys_exit_non_zero_returns_the_code_as_failure() -> None:
    """``sys.exit(3)`` ends the script as a failure with exit status 3, logged at ERROR."""

    exit_status, error_records = _run_script_recording_errors(["import sys", "sys.exit(3)"],
                                                              "test-embeddedpython-exit-code")

    verification.assert_equal(exit_status, 3)
    verification.assert_equal(len(error_records), 1)
    return


def test_perform_task_sys_exit_with_message_is_a_failure_and_records_the_message() -> None:
    """``sys.exit('message')`` ends the script as a failure (status 1) and logs the message."""

    exit_status, error_records = _run_script_recording_errors(["import sys", "sys.exit('disk is full')"],
                                                              "test-embeddedpython-exit-message")

    verification.assert_equal(exit_status, 1)
    verification.assert_equal(len(error_records), 1)
    verification.assert_true("disk is full" in error_records[0].getMessage())
    return


def test_perform_task_sys_exit_failure_takes_the_onfailure_route() -> None:
    """A script that calls ``sys.exit(2)`` inside a workflow routes to its ``onfailure`` handler."""

    exiting_task = EmbeddedPython(ordinal="1", label="exits", logger=_make_logger(),
                                  task_info={"script": ["import sys", "sys.exit(2)"], "onfailure": "handler"})
    handler_task = EmbeddedPython(ordinal="2", label="handler", logger=_make_logger(),
                                  task_info={"script": ["flowstate['handled'] = True"]})
    flowstate_probe = EmbeddedPython(ordinal="3", label="probe", logger=_make_logger(),
                                     task_info={"script": ["import sys", "sys.exit(0 if flowstate.get('handled') else 5)"]})

    workflow = Workflow(environment={}, parameters={}, flow=[exiting_task, handler_task, flowstate_probe])

    result_code = FlowEngine().execute(workflow=workflow)

    verification.assert_equal(result_code, 0)
    return
