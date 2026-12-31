"""Five reference implementations of the public Delegation and Proactive act interfaces."""

from .dialogue import Interview, Workflow
from .oversight import Review
from .planning import Planner
from .resources import Allocator


def workflow():
    return Workflow()


def planner():
    return Planner()


def review():
    return Review()


def interview():
    return Interview()


def allocator():
    return Allocator()


FACTORIES = {
    "workflow": workflow,
    "planner": planner,
    "review": review,
    "interview": interview,
    "allocator": allocator,
}
