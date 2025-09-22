class WallConstructionError(Exception):
    """Base exception for wall construction errors"""
    pass


class InvalidSectionDataError(WallConstructionError):
    """Raised when section data is invalid"""
    pass


class SimulationTimeoutError(WallConstructionError):
    """Raised when simulation exceeds maximum days"""
    pass


class TeamActivityError(WallConstructionError):
    """Raised for team activity related errors"""
    pass