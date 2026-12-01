class RockAgentError(Exception):
    """Base class for all platform errors."""


class NotFound(RockAgentError):
    pass


class ValidationError(RockAgentError):
    def __init__(self, problems):
        self.problems = [problems] if isinstance(problems, str) else list(problems)
        super().__init__("; ".join(self.problems))


class TransitionError(RockAgentError):
    """A status change was refused."""


class EvidenceError(RockAgentError):
    """Supplied evidence contradicts what the platform can observe."""


class FrozenRecordError(RockAgentError):
    """An attempt was made to alter or replace a preserved record."""
