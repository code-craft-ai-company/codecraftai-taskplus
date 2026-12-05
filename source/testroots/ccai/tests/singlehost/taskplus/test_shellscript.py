"""Tests for the :class:`ShellScript` task class."""

from typing import Any, Dict, List

import logging
import os
import shutil
import sys
import tempfile
import unittest.mock

from ccai.testbase import verification

from ccai.runtime.optionoverrides import AM_RUNTIME_OPTION_OVERRIDES
from ccai.thisapp.persona import APP_PERSONA_ESTABLISHED, establish_app_persona

from ccai.taskplus.model.task import Task
from ccai.taskplus.tasks.shellscript import ShellScript


def _make_logger() -> logging.Logger:
    rtnval = logging.getLogger("test")
    return rtnval


def _ensure_runtime_paths_configured() -> None:
    """
        Ensure the application persona is established and the output
        directory runtime variable is set so that
        :py:func:`ccai.thisapp.paths.get_temporary_file` is able to
        resolve a temporary directory.
    """

    if not APP_PERSONA_ESTABLISHED:
        establish_app_persona(name="codecraftai-taskplus", logger_name="codecraftai-taskplus", log_basename="codecraftai-taskplus")

    output_dir = tempfile.mkdtemp(prefix="taskplus-test-output-")
    AM_RUNTIME_OPTION_OVERRIDES.override_output_directory(output_directory=output_dir)
    return


# ---------------------------------------------------------------------------
# Construction
# ---------------------------------------------------------------------------


def test_construct_stores_script_property() -> None:
    """Constructing :class:`ShellScript` stores the ``script`` from ``task_info``."""

    script_lines: List[str] = ["#!/usr/bin/env bash", "exit 0"]
    task_info: Dict[str, Any] = {"script": script_lines}
    task = ShellScript(ordinal="1", label="sh", task_info=task_info, logger=_make_logger())

    stored_script = task.script

    verification.assert_equal(stored_script, script_lines)
    return


def test_construct_is_a_task() -> None:
    """A :class:`ShellScript` instance is also a :class:`Task`."""

    task_info: Dict[str, Any] = {"script": ["exit 0"]}
    task = ShellScript(ordinal="1", label="sh", task_info=task_info, logger=_make_logger())

    is_task = isinstance(task, Task)

    verification.assert_equal(is_task, True)
    return


def test_construct_missing_script_key_raises_keyerror() -> None:
    """Constructing :class:`ShellScript` without a ``script`` key raises :class:`KeyError`."""

    raised = False
    try:
        ShellScript(ordinal="1", label="sh", task_info={}, logger=_make_logger())
    except KeyError:
        raised = True

    verification.assert_equal(raised, True)
    return


# ---------------------------------------------------------------------------
# perform_task
# ---------------------------------------------------------------------------


def test_perform_task_with_exit_zero_returns_zero() -> None:
    """:py:meth:`perform_task` writes the script to a temp file and returns the exit code."""

    _ensure_runtime_paths_configured()

    task_info: Dict[str, Any] = {"script": ["exit 0"]}
    task = ShellScript(ordinal="1", label="sh", task_info=task_info, logger=_make_logger())

    exit_code = task.perform_task(environment={}, parameters={}, flowstate={})

    verification.assert_equal(exit_code, 0)
    return


def test_perform_task_with_exit_five_returns_five() -> None:
    """:py:meth:`perform_task` propagates a non-zero shell exit code."""

    _ensure_runtime_paths_configured()

    task_info: Dict[str, Any] = {"script": ["exit 5"]}
    task = ShellScript(ordinal="2", label="sh", task_info=task_info, logger=_make_logger())

    exit_code = task.perform_task(environment={}, parameters={}, flowstate={})

    verification.assert_equal(exit_code, 5)
    return


def _make_temporary_file_factory(directory: str):
    """
        Build a replacement for :py:func:`ccai.thisapp.paths.get_temporary_file` that creates
        the temporary script in ``directory`` (the output directory is cached on first use).

        :param directory: The directory in which the temporary files are created.

        :returns: The replacement function.
    """

    def _temporary_file(suffix: str = "", prefix: str = "") -> str:
        fd, path = tempfile.mkstemp(suffix=suffix, prefix=prefix, dir=directory)
        os.close(fd)
        return path

    rtnval = _temporary_file
    return rtnval


def test_perform_task_with_non_utf8_output_returns_exit_code() -> None:
    """:py:meth:`perform_task` returns the exit code of a script whose output is not valid UTF-8 (MYT-498)."""

    _ensure_runtime_paths_configured()

    script_line = '"%s" -c "import sys; sys.stdout.buffer.write(bytes([255, 254]))"' % sys.executable
    task_info: Dict[str, Any] = {"script": [script_line]}
    task = ShellScript(ordinal="3", label="sh", task_info=task_info, logger=_make_logger())

    exit_code = task.perform_task(environment={}, parameters={}, flowstate={})

    verification.assert_equal(exit_code, 0)
    return


def test_perform_task_runs_when_output_directory_contains_a_space() -> None:
    """:py:meth:`perform_task` runs the script when its temporary path contains a space (MYT-813)."""

    space_dir = tempfile.mkdtemp(prefix="taskplus test out ")
    try:
        task_info: Dict[str, Any] = {"script": ["exit 0"]}
        task = ShellScript(ordinal="4", label="sh", task_info=task_info, logger=_make_logger())

        with unittest.mock.patch("ccai.taskplus.tasks.shellscript.get_temporary_file",
                                 _make_temporary_file_factory(space_dir)):
            exit_code = task.perform_task(environment={}, parameters={}, flowstate={})
    finally:
        shutil.rmtree(space_dir, ignore_errors=True)

    verification.assert_equal(exit_code, 0)
    return


def test_perform_task_accepts_a_block_string_script() -> None:
    """:py:meth:`perform_task` runs a script given as a YAML block string as-is (MYT-813)."""

    _ensure_runtime_paths_configured()

    task_info: Dict[str, Any] = {"script": "echo one\nexit 7\n"}
    task = ShellScript(ordinal="5", label="sh", task_info=task_info, logger=_make_logger())

    exit_code = task.perform_task(environment={}, parameters={}, flowstate={})

    verification.assert_equal(exit_code, 7)
    return


def test_perform_task_removes_the_temporary_script() -> None:
    """:py:meth:`perform_task` removes the temporary script file after it has run (MYT-813)."""

    script_dir = tempfile.mkdtemp(prefix="taskplus-test-scripts-")
    try:
        task_info: Dict[str, Any] = {"script": ["exit 0"]}
        task = ShellScript(ordinal="6", label="sh", task_info=task_info, logger=_make_logger())

        with unittest.mock.patch("ccai.taskplus.tasks.shellscript.get_temporary_file",
                                 _make_temporary_file_factory(script_dir)):
            task.perform_task(environment={}, parameters={}, flowstate={})

        remaining_files = os.listdir(script_dir)
    finally:
        shutil.rmtree(script_dir, ignore_errors=True)

    verification.assert_equal(remaining_files, [])
    return
