"""The shared queue as pure functions: whose job is next, and when each job will start and finish.

Fair share: people take turns. The next turn goes to the person whose last turn is longest ago; inside one person's jobs
the place in his own list counts. Someone at the per-person limit waits while others have jobs waiting, and only then.
Jobs an admin put in front (boost) come before all turns."""
import statistics
from dataclasses import dataclass


@dataclass
class Job:
    id: str
    author: int
    pos: float = 0              # place among the author's waiting jobs
    iters: int = 0
    key: str = None             # equal keys = the same simulation, computed once
    boost: bool = False
    left: float = None          # running jobs: seconds to the end, None = unknown
    hidden: bool = False        # only on this machine


def pick(waiting, running, turns, limit, over=()):
    """the waiting job that gets the next free slot. running = [author], turns = {author: number of his last turn}, over = authors
    who used up their computing time: their turn comes when nobody else waits"""
    boosted = [j for j in waiting if j.boost]
    if boosted:
        return min(boosted, key=lambda j: j.pos)
    first = {}
    for j in waiting:
        if j.author not in first or j.pos < first[j.author].pos:
            first[j.author] = j
    return min(first.values(), default=None,
               key=lambda j: (j.author in over, running.count(j.author) >= limit, turns.get(j.author, 0), j.pos))


class Line:
    """waiting jobs, taken out in the order of `pick` without looking at all of them each time"""

    def __init__(self, waiting):
        self.gone, self.own, self.keys = set(), {}, {}
        self.boosted = sorted((j for j in waiting if j.boost), key=lambda j: j.pos)[::-1]
        for j in sorted(waiting, key=lambda j: j.pos, reverse=True):
            self.own.setdefault(j.author, []).append(j)
            if j.key:
                self.keys.setdefault(j.key, []).append(j)
        self.left = len(waiting)

    def __bool__(self):
        return self.left > 0

    def next(self, jobs):
        while jobs and jobs[-1].id in self.gone:
            jobs.pop()
        return jobs[-1] if jobs else None

    def take(self, running, turns, limit, over=()):
        """[the next job, those with the same key]"""
        j = self.next(self.boosted) or pick([x for jobs in self.own.values() if (x := self.next(jobs))], running, turns, limit, over)
        same = [j, *(w for w in reversed(self.keys.get(j.key, ())) if w is not j and w.id not in self.gone)]
        self.gone.update(w.id for w in same)
        self.left -= len(same)
        return same


class Speeds:
    """what finished runs took: seconds per iteration by number of parallel jobs, and the time around the loop"""

    def __init__(self, rows=(), live=()):
        """rows = finished runs, newest first [{parallel, per_iter, around}]; live = seconds per iteration of running jobs
        (used only while nothing has finished yet)"""
        by = {}
        for r in rows:
            by.setdefault(max(1, round(r['parallel'])), []).append(r['per_iter'])
        self.by = {p: statistics.median(v[:20]) for p, v in by.items()}
        self.around = statistics.median([r['around'] for r in rows][:20]) if rows else None
        self.live = statistics.median(live) if live else None

    def per_iter(self, parallel):
        """measured at this load, else at the nearest known one; None = no data"""
        if not self.by:
            return self.live
        return self.by[min(self.by, key=lambda p: (abs(p - parallel), p))]

    def duration(self, iters, parallel):
        v = self.per_iter(parallel)
        return None if v is None else v * iters + (self.around or 0)


def plan(slots, running, waiting, turns, limit, speeds, over=()):
    """plays the scheduler forward: ({job id: (seconds to start, seconds to end)}, [waiting ids in starting order]).
    None = unknown: nothing that depends on a job of unknown length gets a time. Jobs get slower the more of them run
    side by side, as far as that was measured. Finished jobs of `running` may share a slot (equal key)."""
    turns, waiting = dict(turns), Line(waiting)
    turn = max(turns.values(), default=0)
    out, order = {}, []
    level = max(1, len(running))                        # `left` holds for this many parallel jobs
    active = [[j.left, j.author, [j.id]] for j in running]
    for j in running:
        out[j.id] = (0.0, None)

    def start(when):
        nonlocal turn
        same = waiting.take([a[1] for a in active], turns, limit, over)
        j = same[0]
        turn += 1
        turns[j.author] = turn
        for w in same:
            out[w.id] = (when, None)
            order.append(w.id)
        return j, [w.id for w in same]

    now, blind = 0.0, False
    while active or waiting and slots > 0:
        while waiting and len(active) < slots:
            j, ids = start(now)
            active.append([speeds.duration(j.iters, level), j.author, ids])
        known = [a for a in active if a[0] is not None]
        if not known:
            break
        nxt = min(known, key=lambda a: a[0])
        a, b = speeds.per_iter(len(active)), speeds.per_iter(level)
        now += nxt[0] * (a / b if a and b else 1)
        done = nxt[0]
        for k in known:
            k[0] -= done
        blind = blind or len(known) < len(active)
        active.remove(nxt)
        for id in nxt[2]:
            out[id] = (out[id][0], now)
        if blind and waiting:                           # the job of unknown length may make room before that
            break
    while waiting:                                      # no times for these, but their order is known
        active = []
        start(None)
    return out, order
