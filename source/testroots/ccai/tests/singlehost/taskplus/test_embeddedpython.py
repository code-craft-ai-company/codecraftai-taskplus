"""Tests for the :class:`EmbeddedPython` task class."""

from typing import Any, Dict, List

import logging

from ccai.testbase import verification

from ccai.taskplus.model.task import Task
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
