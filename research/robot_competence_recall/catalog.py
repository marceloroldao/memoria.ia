"""Extract reusable action sequences from independently successful experiences."""

from collections import defaultdict
from dataclasses import dataclass
from math import floor

from research.robot_competence.motion import Command, Status
from research.robot_skill_physics.benchmark import number


HISTORY = "competence-training/"
LENGTHS = (3, 4)
MIN_SUPPORT = 3
BUCKET = 0.5


@dataclass(frozen=True)
class Context:
    terrain: int
    grade: float
    curve: float
    clearance: float
    distance: float
    speed: float
    offset: float

    @property
    def orientation(self) -> int:
        return 1 if self.curve >= 0 else -1

    @property
    def bucket(self) -> int:
        return floor(self.distance / BUCKET)


def mirror(command: Command, orientation: int) -> Command:
    return Command(command.skill, command.effort, command.steer * orientation)


@dataclass(frozen=True)
class Witness:
    episode: str
    context: Context


@dataclass(frozen=True)
class Pattern:
    actions: tuple[Command, ...]
    support: int


def learn_catalog(observations):
    episodes = defaultdict(list)
    for observation in observations:
        if not observation.lineage.startswith(HISTORY):
            continue
        tag, terrain, grade, curve, clearance, end, x, y, speed, skill, effort, steer = observation.prefix
        context = Context(terrain, number(grade), number(curve), number(clearance),
                          number(end) - number(x), number(speed), number(y))
        command = Command(skill, number(effort), steer - 1)
        episodes[observation.lineage].append((context, command, Status(observation.outcome & 7)))

    candidates = defaultdict(list)
    for episode, steps in episodes.items():
        if steps[-1][2] != Status.ARRIVED:
            continue
        for length in LENGTHS:
            if len(steps) < length:
                continue
            suffix = steps[-length:]
            context = suffix[0][0]
            actions = tuple(mirror(command, context.orientation) for _, command, _ in suffix)
            if len(set(actions)) >= 2:
                candidates[actions].append(Witness(episode, context))

    index = defaultdict(list)
    patterns = []
    for actions, witnesses in candidates.items():
        support = len({witness.episode for witness in witnesses})
        if support < MIN_SUPPORT:
            continue
        pattern = Pattern(actions, support)
        patterns.append(pattern)
        for witness in witnesses:
            context = witness.context
            index[context.terrain, context.bucket].append((pattern, witness))
    return tuple(patterns), dict(index)


def retrieve(index, context: Context, limit: int = 3):
    best = {}
    comparisons = 0
    for bucket in range(context.bucket - 1, context.bucket + 2):
        for pattern, witness in index.get((context.terrain, bucket), ()):
            comparisons += 1
            previous = witness.context
            distance = abs(previous.distance - context.distance)
            velocity = abs(previous.speed - context.speed)
            if distance > 0.5 or velocity > 0.27:
                continue
            offset = abs(previous.orientation * previous.offset - context.orientation * context.offset)
            similarity = (
                1.8 * distance + 2.0 * velocity + offset
                + abs(previous.grade - context.grade)
                + 0.25 * abs(abs(previous.curve) - abs(context.curve))
                + 0.25 * abs(previous.clearance - context.clearance)
            )
            rank = (similarity, -pattern.support, witness.episode)
            if pattern not in best or rank < best[pattern]:
                best[pattern] = rank
    ordered = sorted(best, key=best.__getitem__)[:limit]
    return ordered, comparisons
