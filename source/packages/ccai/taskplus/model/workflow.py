

__author__ = "Myron Walker"
__copyright__ = "Copyright 2025, Code Craft AI LLC"
__credits__ = []

from typing import Any, Dict, List, Optional


import logging


import os

from io import TextIOWrapper
from pprint import pformat

import yaml

from ccai.errors.exceptions import ConfigurationError

from ccai.xmodules.ximport import import_by_name
from ccai.xmodules.xformatting import indent_lines

from ccai.taskplus.model.flownode import FlowNode
from ccai.taskplus.model.task import Task
from ccai.taskplus.model.taskgroup import TaskGroup

logger = logging.getLogger()


def full_node_name(name_prefix: str, label: str) -> str:
    """
        Builds the full dotted name of a flow node: the labels of its enclosing task
        groups and its own label joined with ``.`` (a top-level node's full name is
        its label).

        :param name_prefix: The full dotted name of the enclosing task group, or ``""``
                            for a top-level node.
        :param label: The label of the node.

        :returns: The full dotted name of the node.
    """
    rtnval = label
    if len(name_prefix) > 0:
        rtnval = f"{name_prefix}.{label}"
    return rtnval


def collect_node_names(flow_items: List[FlowNode], name_prefix: str = "") -> List[str]:
    """
        Collects the full dotted names of every node in a flow, including the nodes
        inside task groups.

        :param flow_items: The flow nodes to walk.
        :param name_prefix: The full dotted name of the task group that holds ``flow_items``.

        :returns: The full dotted names in flow order.
    """
    rtnval = []

    for fitem in flow_items:
        node_name = full_node_name(name_prefix, fitem.label)
        rtnval.append(node_name)

        if isinstance(fitem, TaskGroup):
            rtnval.extend(collect_node_names(fitem.items, name_prefix=node_name))

    return rtnval


def resolve_jump_target(node_names: List[str], source_name: str, target: str) -> Optional[str]:
    """
        Resolves an ``onfailure`` / ``onsuccess`` target to the full dotted name of a
        flow node.  The target is looked up relative to the task groups that enclose
        the source task, innermost first, ending with the top level; so a top-level
        node or a task inside a group is found by its full dotted name
        (``group.task``) from anywhere, and a sibling inside the same group is also
        found by its own label.

        :param node_names: The full dotted names of every node in the flow.
        :param source_name: The full dotted name of the task that jumps.
        :param target: The ``onfailure`` / ``onsuccess`` value of the task.

        :returns: The full dotted name of the target node, or ``None`` if no node matches.
    """
    rtnval = None

    scope_parts = source_name.split(".")[:-1]
    while True:
        candidate = full_node_name(".".join(scope_parts), target)
        if candidate in node_names:
            rtnval = candidate
            break
        if len(scope_parts) == 0:
            break
        scope_parts.pop()

    return rtnval


class Workflow:

    def __init__(self, environment: Dict[str, str], parameters: Dict[str, Any], flow: List[FlowNode]):
        self._environment = environment
        self._parameters = parameters
        self._flow = flow
        return
    
    @property
    def environment(self) -> Dict[str, str]:
        return self._environment
    
    @property
    def flow(self) -> List[FlowNode]:
        return self._flow

    @property
    def parameters(self) -> Dict[str, Any]:
        return self._parameters

    @classmethod
    def parse(cls, workflow_stream: TextIOWrapper) -> "Workflow":

        workflow_info = yaml.safe_load(workflow_stream)

        environment = {}
        if "environment" in workflow_info:
            environment = workflow_info["environment"]

        parameters = {}
        if "parameters" in workflow_info:
            parameters = workflow_info["parameters"]

        if "name" not in workflow_info:
            errmsg = "A workflow document must have a 'name' element."
            raise ConfigurationError(errmsg)

        if "flow" not in workflow_info:
            errmsg = "A workflow document must have a 'flow' element which contains the tasks to be performed."
            raise ConfigurationError(errmsg)

        fnode_info_items = workflow_info["flow"]

        flow_items = cls._process_flow_info_items(fnode_info_items)

        cls._validate_jump_targets(flow_items, collect_node_names(flow_items))

        workflow = Workflow(environment, parameters, flow_items)

        return workflow

    @classmethod
    def _validate_jump_targets(cls, flow_items: List[FlowNode], node_names: List[str], name_prefix: str = ""):
        """
            Checks that every ``onfailure`` / ``onsuccess`` target names a node of the flow.

            :param flow_items: The flow nodes to check.
            :param node_names: The full dotted names of every node in the flow.
            :param name_prefix: The full dotted name of the task group that holds ``flow_items``.

            :raises ConfigurationError: If a target does not resolve to a node of the flow.
        """
        for fitem in flow_items:
            node_name = full_node_name(name_prefix, fitem.label)

            if isinstance(fitem, Task):
                for jump_field, target in (("onfailure", fitem.onfailure), ("onsuccess", fitem.onsuccess)):
                    if target is not None and resolve_jump_target(node_names, node_name, target) is None:
                        errmsg = ("The {} target {!r} of task {!r} does not name a node of the flow; a task "
                                  "inside a task group is named by its full dotted name (group.task).").format(
                                      jump_field, target, node_name)
                        raise ConfigurationError(errmsg)

            elif isinstance(fitem, TaskGroup):
                cls._validate_jump_targets(fitem.items, node_names, name_prefix=node_name)

        return

    @classmethod
    def _process_flow_info_items(cls, fnode_info_items: List[Dict[str, Any]], ordinal_prefix: str="") -> List[FlowNode]:

        flow_items: List[FlowNode] = []

        ordinal_position = 0

        for fnode_info in fnode_info_items:

            ordinal_position += 1

            next_ordinal = str(ordinal_position)
            if len(ordinal_prefix) > 0:
                next_ordinal = f"{ordinal_prefix}.{str(ordinal_position)}"

            if "task" in fnode_info:
                task_label = fnode_info["task"]

                if "taskgroup" in fnode_info:
                    errmsg = "A 'task' node should not have a 'taskgroup' field."
                    raise ConfigurationError(errmsg)

                task_type = fnode_info["tasktype"]

                task_module_name, task_module_class = task_type.split("@")
                task_module = import_by_name(task_module_name)

                if hasattr(task_module, task_module_class):
                    task_class = getattr(task_module, task_module_class)

                    task_inst: Task = task_class(next_ordinal, task_label, fnode_info, logger)
                    flow_items.append(task_inst)
                else:
                    error_msg = "The specified task module %r does not contain a class %r" % (
                        task_module_name, task_module_class)
                    raise ConfigurationError(error_msg) from None

            elif "taskgroup" in fnode_info:

                tg_label = fnode_info["taskgroup"]

                if "items" not in fnode_info:
                    errmsg = "A 'taskgroup' node must have an 'items' field."
                    raise ConfigurationError(errmsg)

                tg_items_info_list = fnode_info["items"]

                tg_titems = cls._process_flow_info_items(tg_items_info_list, ordinal_prefix=next_ordinal)

                tgroup_inst = TaskGroup(next_ordinal, tg_label, fnode_info, tg_titems, logger)
                flow_items.append(tgroup_inst)

            else:
                errmsg_lines = [
                    "Unknown workflow node encountered."
                ]
                errmsg_lines.append(indent_lines(pformat(fnode_info, indent=4, depth=2), level=1))

                errmsg = os.linesep.join(errmsg_lines)
                raise ConfigurationError(errmsg)

        return flow_items