"""
.. module:: outputtext
    :platform: Darwin, Linux, Unix, Windows
    :synopsis: A module that provides the helper used by the command based tasks to turn
               the captured output of a sub-process into text for the task log.

.. moduleauthor:: Myron Walker <myron.walker@gmail.com>
"""

__author__ = "Myron Walker"
__copyright__ = "Copyright 2025, Code Craft AI LLC"
__credits__ = []


def decode_output_text(output: bytes) -> str:
    """
        Decodes the captured output of a sub-process for logging.  Bytes that are not
        valid UTF-8 (binary output, file names or localized messages in another code
        page) are replaced rather than raising, so the exit status of the command is
        still reported.

        :param output: The bytes captured from the stdout or stderr of a sub-process.

        :returns: The decoded text.
    """
    rtnval = output.decode("utf-8", errors="replace")
    return rtnval
