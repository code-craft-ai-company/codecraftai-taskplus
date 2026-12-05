"""Tests for :class:`JumpContext` and :class:`FlowEngine`."""

from typing import Any, Dict, List, Optional, Tuple

import io
import logging
import os
import sys

from ccai.testbase import verification

from ccai.errors.exceptions import ConfigurationError

from ccai.taskplus.model.flowengine import FlowEngine, JumpContext
from ccai.taskplus.model.task import Task
from ccai.taskplus.model.taskgroup import TaskGroup
from ccai.taskplus.model.workflow import Workflow


def _make_logger() -> logging.Logger:
    rtnval = logging.getLogger("test-flowengine")
    return rtnval


class _RecordingTask(Task):
    """
        Concrete :class:`Task` subclass that records each call to
        ``perform_task`` and returns a configurable result code.
    """

    def __init__(self, ordinal: str, label: str, node_info: Dict[str, Any], logger: logging.Logger,
                 return_code: int = 0):
        super().__init__(ordinal, label, node_info, logger)
        self._calls: List[Tuple[Dict[str, str], Dict[str, Any], Dict[str, Any]]] = []
        self._return_code = return_code
        return

    @property
    def calls(self) -> List[Tuple[Dict[str, str], Dict[str, Any], Dict[str, Any]]]:
        return self._calls

    @property
    def call_count(self) -> int:
        rtnval = len(self._calls)
        return rtnval

    def perform_task(self, environment: Dict[str, str], parameters: Optional[Dict[str, Any]],
                     flowstate: Dict[str, Any]) -> int:
        self._calls.append((environment, parameters, flowstate))
        rtnval = self._return_code
        return rtnval


def _make_task(label: str, ordinal: str = "1", return_code: int = 0,
               node_info: Optional[Dict[str, Any]] = None) -> _RecordingTask:
    """
        Build a :class:`_RecordingTask` with the supplied configuration.

        :param label: The task label.
        :param ordinal: The ordinal string for the task.
        :param return_code: The return code that ``perform_task`` will produce.
        :param node_info: Optional node_info dict (defaults to ``{}``).

        :returns: A new :class:`_RecordingTask` instance.
    """
    if node_info is None:
        node_info = {}

    rtnval = _RecordingTask(ordinal=ordinal, label=label, node_info=node_info,
                            logger=_make_logger(), return_code=return_code)
    return rtnval


# ---------------------------------------------------------------------------
# JumpContext
# ---------------------------------------------------------------------------


def test_jump_context_initial_seeking_node_is_none() -> None:
    """A fresh :class:`JumpContext` has ``seeking_node`` set to ``None``."""

    ctx = JumpContext()

    seeking_value = ctx.seeking_node

    verification.assert_equal(seeking_value, None)
    return


def test_jump_context_seeking_node_can_be_assigned() -> None:
    """The :py:attr:`seeking_node` field can be assigned a node label."""

    ctx = JumpContext()

    ctx.seeking_node = "rescue"

    verification.assert_equal(ctx.seeking_node, "rescue")
    return


# ---------------------------------------------------------------------------
# FlowEngine.evaluate_expression
# ---------------------------------------------------------------------------


def test_evaluate_expression_simple_true_literal_returns_true() -> None:
    """``evaluate_expression`` returns ``True`` for the literal 'True'."""

    engine = FlowEngine()

    result_value = engine.evaluate_expression(if_expr="True", environment={}, parameters={}, flowstate={})

    verification.assert_equal(result_value, True)
    return


def test_evaluate_expression_simple_false_literal_returns_false() -> None:
    """``evaluate_expression`` returns ``False`` for the literal 'False'."""

    engine = FlowEngine()

    result_value = engine.evaluate_expression(if_expr="False", environment={}, parameters={}, flowstate={})

    verification.assert_equal(result_value, False)
    return


def test_evaluate_expression_arithmetic_equality_returns_true() -> None:
    """``evaluate_expression`` returns ``True`` for '1 + 1 == 2'."""

    engine = FlowEngine()

    result_value = engine.evaluate_expression(if_expr="1 + 1 == 2", environment={}, parameters={}, flowstate={})

    verification.assert_equal(result_value, True)
    return


def test_evaluate_expression_can_read_flowstate() -> None:
    """``evaluate_expression`` exposes the per-run ``flowstate`` argument as a local named ``flowstate``."""

    engine = FlowEngine()

    result_value = engine.evaluate_expression(
        if_expr="flowstate['key'] == 'value'",
        environment={},
        parameters={},
        flowstate={"key": "value"},
    )

    verification.assert_equal(result_value, True)
    return


def test_evaluate_expression_can_read_environment() -> None:
    """``evaluate_expression`` exposes the ``environment`` parameter to the expression."""

    engine = FlowEngine()

    result_value = engine.evaluate_expression(
        if_expr="environment['VAR'] == 'X'",
        environment={"VAR": "X"},
        parameters={},
        flowstate={},
    )

    verification.assert_equal(result_value, True)
    return


def test_evaluate_expression_can_read_parameters() -> None:
    """``evaluate_expression`` exposes the ``parameters`` parameter to the expression."""

    engine = FlowEngine()

    result_value = engine.evaluate_expression(
        if_expr="parameters['count'] == 3",
        environment={},
        parameters={"count": 3},
        flowstate={},
    )

    verification.assert_equal(result_value, True)
    return


# ---------------------------------------------------------------------------
# FlowEngine.execute - basic success / failure
# ---------------------------------------------------------------------------


def test_execute_returns_zero_when_all_tasks_succeed() -> None:
    """Executing a workflow with all-success tasks yields a result of 0."""

    task_a = _make_task(label="a", ordinal="1", return_code=0)
    task_b = _make_task(label="b", ordinal="2", return_code=0)
    workflow = Workflow(environment={}, parameters={}, flow=[task_a, task_b])

    engine = FlowEngine()

    result_code = engine.execute(workflow=workflow)

    verification.assert_equal(result_code, 0)
    verification.assert_equal(task_a.call_count, 1)
    verification.assert_equal(task_b.call_count, 1)
    return


def test_execute_runs_each_task_exactly_once_for_simple_flow() -> None:
    """Each task in a simple flat flow must be invoked exactly once."""

    task_a = _make_task(label="a", ordinal="1", return_code=0)
    task_b = _make_task(label="b", ordinal="2", return_code=0)
    task_c = _make_task(label="c", ordinal="3", return_code=0)
    workflow = Workflow(environment={}, parameters={}, flow=[task_a, task_b, task_c])

    engine = FlowEngine()

    engine.execute(workflow=workflow)

    verification.assert_equal(task_a.call_count, 1)
    verification.assert_equal(task_b.call_count, 1)
    verification.assert_equal(task_c.call_count, 1)
    return


def test_execute_passes_environment_and_parameters_to_task() -> None:
    """The environment and parameters passed in the workflow reach the task."""

    environment: Dict[str, str] = {"K": "V"}
    parameters: Dict[str, Any] = {"alpha": 7}
    task_a = _make_task(label="a", ordinal="1", return_code=0)
    workflow = Workflow(environment=environment, parameters=parameters, flow=[task_a])

    engine = FlowEngine()

    engine.execute(workflow=workflow)

    only_call = task_a.calls[0]
    seen_env = only_call[0]
    seen_params = only_call[1]

    verification.assert_equal(seen_env, environment)
    verification.assert_equal(seen_params, parameters)
    return


# ---------------------------------------------------------------------------
# FlowEngine.execute - if_expr conditional skipping
# ---------------------------------------------------------------------------


def test_execute_skips_task_when_if_expr_is_false() -> None:
    """A task whose ``if`` expression evaluates to ``False`` must not be invoked."""

    skip_node_info: Dict[str, Any] = {"if": "False"}
    task_skip = _make_task(label="skip-me", ordinal="1", return_code=0, node_info=skip_node_info)
    workflow = Workflow(environment={}, parameters={}, flow=[task_skip])

    engine = FlowEngine()

    result_code = engine.execute(workflow=workflow)

    verification.assert_equal(result_code, 0)
    verification.assert_equal(task_skip.call_count, 0)
    return


def test_execute_runs_task_when_if_expr_is_true() -> None:
    """A task whose ``if`` expression evaluates to ``True`` must be invoked."""

    run_node_info: Dict[str, Any] = {"if": "True"}
    task_run = _make_task(label="run-me", ordinal="1", return_code=0, node_info=run_node_info)
    workflow = Workflow(environment={}, parameters={}, flow=[task_run])

    engine = FlowEngine()

    engine.execute(workflow=workflow)

    verification.assert_equal(task_run.call_count, 1)
    return


# ---------------------------------------------------------------------------
# FlowEngine.execute - task group recursion
# ---------------------------------------------------------------------------


def test_execute_recurses_into_taskgroup_items() -> None:
    """``execute`` must recurse into a :class:`TaskGroup` and invoke its items."""

    inner_a = _make_task(label="inner-a", ordinal="1.1", return_code=0)
    inner_b = _make_task(label="inner-b", ordinal="1.2", return_code=0)
    group = TaskGroup(ordinal="1", label="grp", node_info={}, items=[inner_a, inner_b],
                      logger=_make_logger())

    workflow = Workflow(environment={}, parameters={}, flow=[group])
    engine = FlowEngine()

    result_code = engine.execute(workflow=workflow)

    verification.assert_equal(result_code, 0)
    verification.assert_equal(inner_a.call_count, 1)
    verification.assert_equal(inner_b.call_count, 1)
    return


def test_execute_recurses_into_deeply_nested_taskgroup() -> None:
    """``execute`` must recurse through multiple :class:`TaskGroup` levels."""

    deep_task = _make_task(label="deep", ordinal="1.1.1", return_code=0)
    inner_group = TaskGroup(ordinal="1.1", label="inner", node_info={}, items=[deep_task],
                            logger=_make_logger())
    outer_group = TaskGroup(ordinal="1", label="outer", node_info={}, items=[inner_group],
                            logger=_make_logger())

    workflow = Workflow(environment={}, parameters={}, flow=[outer_group])
    engine = FlowEngine()

    engine.execute(workflow=workflow)

    verification.assert_equal(deep_task.call_count, 1)
    return


# ---------------------------------------------------------------------------
# FlowEngine.execute - onfailure / onsuccess jump semantics
# ---------------------------------------------------------------------------


def test_execute_onfailure_jumps_to_named_node_and_skips_others() -> None:
    """A failing task with ``onfailure: rescue`` must skip subsequent tasks until 'rescue'."""

    fail_node_info: Dict[str, Any] = {"onfailure": "rescue"}
    failing_task = _make_task(label="failer", ordinal="1", return_code=1,
                              node_info=fail_node_info)
    skipped_task = _make_task(label="skipped", ordinal="2", return_code=0)
    rescue_task = _make_task(label="rescue", ordinal="3", return_code=0)
    after_rescue = _make_task(label="after", ordinal="4", return_code=0)

    flow_items = [failing_task, skipped_task, rescue_task, after_rescue]
    workflow = Workflow(environment={}, parameters={}, flow=flow_items)
    engine = FlowEngine()

    engine.execute(workflow=workflow)

    verification.assert_equal(failing_task.call_count, 1)
    verification.assert_equal(skipped_task.call_count, 0)
    verification.assert_equal(rescue_task.call_count, 1)
    verification.assert_equal(after_rescue.call_count, 1)
    return


def test_execute_onsuccess_jumps_to_named_node_and_skips_others() -> None:
    """A succeeding task with ``onsuccess: target`` must skip subsequent tasks until 'target'."""

    success_node_info: Dict[str, Any] = {"onsuccess": "target"}
    succ_task = _make_task(label="succ", ordinal="1", return_code=0,
                           node_info=success_node_info)
    skipped_task = _make_task(label="skipped", ordinal="2", return_code=0)
    target_task = _make_task(label="target", ordinal="3", return_code=0)
    after_target = _make_task(label="after", ordinal="4", return_code=0)

    flow_items = [succ_task, skipped_task, target_task, after_target]
    workflow = Workflow(environment={}, parameters={}, flow=flow_items)
    engine = FlowEngine()

    engine.execute(workflow=workflow)

    verification.assert_equal(succ_task.call_count, 1)
    verification.assert_equal(skipped_task.call_count, 0)
    verification.assert_equal(target_task.call_count, 1)
    verification.assert_equal(after_target.call_count, 1)
    return


def test_execute_onfailure_without_handler_does_not_jump() -> None:
    """A failing task without an ``onfailure`` handler does not jump, but the
    unhandled failure surfaces as a non-zero result code."""

    failing_task = _make_task(label="failer", ordinal="1", return_code=1)
    next_task = _make_task(label="next", ordinal="2", return_code=0)
    workflow = Workflow(environment={}, parameters={}, flow=[failing_task, next_task])
    engine = FlowEngine()

    result_code = engine.execute(workflow=workflow)

    verification.assert_equal(failing_task.call_count, 1)
    verification.assert_equal(next_task.call_count, 1)
    verification.assert_equal(result_code, 1)
    return


def test_execute_onsuccess_without_handler_does_not_jump() -> None:
    """A succeeding task without an ``onsuccess`` field falls through normally."""

    succ_task = _make_task(label="succ", ordinal="1", return_code=0)
    next_task = _make_task(label="next", ordinal="2", return_code=0)
    workflow = Workflow(environment={}, parameters={}, flow=[succ_task, next_task])
    engine = FlowEngine()

    engine.execute(workflow=workflow)

    verification.assert_equal(succ_task.call_count, 1)
    verification.assert_equal(next_task.call_count, 1)
    return


def test_execute_with_empty_flow_returns_zero() -> None:
    """Executing a workflow with no flow items yields a result of 0."""

    workflow = Workflow(environment={}, parameters={}, flow=[])
    engine = FlowEngine()

    result_code = engine.execute(workflow=workflow)

    verification.assert_equal(result_code, 0)
    return


# ---------------------------------------------------------------------------
# FlowEngine.execute - workflow environment (MYT-495)
# ---------------------------------------------------------------------------


def _python_command(code: str) -> str:
    """
        Build a shell command line that runs ``code`` with the current Python interpreter,
        valid for both '/bin/sh' and 'cmd.exe'.

        :param code: The python source to run; it must not contain double quotes.

        :returns: The command line.
    """
    rtnval = '"%s" -c "%s"' % (sys.executable, code)
    return rtnval


def test_execute_publishes_workflow_environment_to_run_command() -> None:
    """A variable of the workflow 'environment' section is visible to the commands the workflow runs."""

    env_key = "TASKPLUS_TEST_FLOW_ENV"
    os.environ.pop(env_key, None)

    check_code = "import os, sys; sys.exit(0 if os.environ.get('%s') == 'hello' else 1)" % env_key
    document = os.linesep.join([
        "name: env",
        "environment:",
        "  %s: hello" % env_key,
        "flow:",
        "  - task: check",
        "    tasktype: ccai.taskplus.tasks.runcommand@RunCommand",
        "    command: '%s'" % _python_command(check_code).replace("'", "''"),
    ])
    workflow = Workflow.parse(io.StringIO(document))

    try:
        result_code = FlowEngine().execute(workflow=workflow)
    finally:
        os.environ.pop(env_key, None)

    verification.assert_equal(result_code, 0)
    return


def test_execute_restores_process_environment_after_the_run() -> None:
    """The workflow 'environment' section is published only for the run of the flow."""

    env_key = "TASKPLUS_TEST_FLOW_ENV_RESTORE"
    os.environ.pop(env_key, None)

    task_a = _make_task(label="a", ordinal="1", return_code=0)
    workflow = Workflow(environment={env_key: "set"}, parameters={}, flow=[task_a])

    try:
        FlowEngine().execute(workflow=workflow)
        is_set = env_key in os.environ
    finally:
        os.environ.pop(env_key, None)

    verification.assert_equal(is_set, False)
    return


# ---------------------------------------------------------------------------
# FlowEngine.evaluate_expression - YAML booleans and numbers (MYT-812)
# ---------------------------------------------------------------------------


def test_execute_accepts_if_given_as_yaml_boolean_or_number() -> None:
    """'if: true' and 'if: 1' are loaded by YAML as a bool and an int and run the node."""

    document = os.linesep.join([
        "name: ifs",
        "flow:",
        "  - task: yes-bool",
        "    tasktype: ccai.taskplus.tasks.gitcheckout@GitCheckout",
        "    if: true",
        "  - task: yes-int",
        "    tasktype: ccai.taskplus.tasks.gitcheckout@GitCheckout",
        "    if: 1",
    ])
    workflow = Workflow.parse(io.StringIO(document))

    result_code = FlowEngine().execute(workflow=workflow)

    verification.assert_equal(result_code, 0)
    return


def test_evaluate_expression_yaml_false_returns_false() -> None:
    """``evaluate_expression`` returns ``False`` for the YAML boolean ``false``."""

    engine = FlowEngine()

    result_value = engine.evaluate_expression(if_expr=False, environment={}, parameters={}, flowstate={})

    verification.assert_equal(result_value, False)
    return


def test_evaluate_expression_with_list_raises_configuration_error() -> None:
    """An 'if' value that is neither an expression, a boolean nor a number is a ConfigurationError."""

    engine = FlowEngine()

    raised = False
    try:
        engine.evaluate_expression(if_expr=["True"], environment={}, parameters={}, flowstate={})
    except ConfigurationError:
        raised = True

    verification.assert_equal(raised, True)
    return


# ---------------------------------------------------------------------------
# FlowEngine.execute - jump targets inside task groups (MYT-496, D29)
# ---------------------------------------------------------------------------


def test_execute_onfailure_target_inside_a_later_group_runs_by_dotted_name() -> None:
    """An ``onfailure`` target inside a later task group is reached by its full dotted name."""

    failing_task = _make_task(label="fails", ordinal="1", return_code=3,
                              node_info={"onfailure": "cleanup.handler"})
    skipped_task = _make_task(label="skipped", ordinal="2")
    before_handler = _make_task(label="before", ordinal="3.1")
    handler_task = _make_task(label="handler", ordinal="3.2")
    after_handler = _make_task(label="after", ordinal="3.3")
    group = TaskGroup(ordinal="3", label="cleanup", node_info={},
                      items=[before_handler, handler_task, after_handler], logger=_make_logger())
    tail_task = _make_task(label="tail", ordinal="4")

    workflow = Workflow(environment={}, parameters={}, flow=[failing_task, skipped_task, group, tail_task])
    engine = FlowEngine()

    result_code = engine.execute(workflow=workflow)

    verification.assert_equal(skipped_task.call_count, 0)
    verification.assert_equal(before_handler.call_count, 0)
    verification.assert_equal(handler_task.call_count, 1)
    verification.assert_equal(after_handler.call_count, 1)
    verification.assert_equal(tail_task.call_count, 1)
    verification.assert_equal(result_code, 0)
    return


def test_execute_onsuccess_target_inside_a_nested_group_runs_by_dotted_name() -> None:
    """An ``onsuccess`` target two task groups deep is reached by its full dotted name."""

    succ_task = _make_task(label="succ", ordinal="1", node_info={"onsuccess": "outer.inner.target"})
    outer_head = _make_task(label="head", ordinal="2.1")
    target_task = _make_task(label="target", ordinal="2.2.1")
    inner_group = TaskGroup(ordinal="2.2", label="inner", node_info={}, items=[target_task],
                            logger=_make_logger())
    outer_group = TaskGroup(ordinal="2", label="outer", node_info={}, items=[outer_head, inner_group],
                            logger=_make_logger())

    workflow = Workflow(environment={}, parameters={}, flow=[succ_task, outer_group])
    engine = FlowEngine()

    result_code = engine.execute(workflow=workflow)

    verification.assert_equal(outer_head.call_count, 0)
    verification.assert_equal(target_task.call_count, 1)
    verification.assert_equal(result_code, 0)
    return


def test_execute_task_inside_group_can_jump_to_sibling_or_top_level_node() -> None:
    """A task inside a group reaches a sibling by its label and a top-level node by its name."""

    sibling_jumper = _make_task(label="jumper", ordinal="1.1", node_info={"onsuccess": "sibling"})
    skipped_in_group = _make_task(label="skipped", ordinal="1.2")
    sibling_task = _make_task(label="sibling", ordinal="1.3", node_info={"onsuccess": "final"})
    group = TaskGroup(ordinal="1", label="grp", node_info={},
                      items=[sibling_jumper, skipped_in_group, sibling_task], logger=_make_logger())
    skipped_top = _make_task(label="skipped-top", ordinal="2")
    final_task = _make_task(label="final", ordinal="3")

    workflow = Workflow(environment={}, parameters={}, flow=[group, skipped_top, final_task])
    engine = FlowEngine()

    result_code = engine.execute(workflow=workflow)

    verification.assert_equal(skipped_in_group.call_count, 0)
    verification.assert_equal(sibling_task.call_count, 1)
    verification.assert_equal(skipped_top.call_count, 0)
    verification.assert_equal(final_task.call_count, 1)
    verification.assert_equal(result_code, 0)
    return


def test_execute_failure_with_unknown_onfailure_target_returns_non_zero() -> None:
    """A failure routed to an ``onfailure`` target that names no node is not a success."""

    failing_task = _make_task(label="fails", ordinal="1", return_code=3,
                              node_info={"onfailure": "no-such-handler"})
    after_task = _make_task(label="after", ordinal="2")

    workflow = Workflow(environment={}, parameters={}, flow=[failing_task, after_task])
    engine = FlowEngine()

    result_code = engine.execute(workflow=workflow)

    verification.assert_not_equal(result_code, 0)
    return


def test_execute_onsuccess_target_never_reached_returns_non_zero() -> None:
    """An ``onsuccess`` target that is never reached (here: an earlier node) fails the run."""

    first_task = _make_task(label="first", ordinal="1")
    succ_task = _make_task(label="succ", ordinal="2", node_info={"onsuccess": "first"})
    after_task = _make_task(label="after", ordinal="3")

    workflow = Workflow(environment={}, parameters={}, flow=[first_task, succ_task, after_task])
    engine = FlowEngine()

    result_code = engine.execute(workflow=workflow)

    verification.assert_equal(after_task.call_count, 0)
    verification.assert_not_equal(result_code, 0)
    return


def test_execute_bare_label_does_not_reach_a_task_inside_another_group() -> None:
    """A task inside a group is targeted by its full dotted name; its bare label does not reach it."""

    failing_task = _make_task(label="fails", ordinal="1", return_code=3,
                              node_info={"onfailure": "handler"})
    handler_task = _make_task(label="handler", ordinal="2.1")
    group = TaskGroup(ordinal="2", label="cleanup", node_info={}, items=[handler_task],
                      logger=_make_logger())

    workflow = Workflow(environment={}, parameters={}, flow=[failing_task, group])
    engine = FlowEngine()

    result_code = engine.execute(workflow=workflow)

    verification.assert_equal(handler_task.call_count, 0)
    verification.assert_not_equal(result_code, 0)
    return
