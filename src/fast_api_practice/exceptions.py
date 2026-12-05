class TaskError(Exception):
    """Base class for task lifecycle and ownership errors."""


class TaskNotFound(TaskError):
    pass


class TaskAlreadyCompleted(TaskError):
    pass


class TaskNotCompleted(TaskError):
    pass


class SessionAlreadyOpen(TaskError):
    pass


class NoOpenSession(TaskError):
    pass


class TaskCompletedNotEditable(TaskError):
    pass
