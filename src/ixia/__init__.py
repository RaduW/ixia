"""Ixia: Markdown sections, images, diagrams and pages as slides that scale to fill the screen."""

__version__ = "0.1.0"


class BuildError(Exception):
    """A problem in the deck or its sources that stops the build; the message says what and where."""
