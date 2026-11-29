"""Явные моменты наблюдений, сохранение физики и совместимость продолжения."""

from copy import deepcopy

from ..checks import Checks
from ..resume.evaluate import cases as resume_cases


def cases():
    base = deepcopy(resume_cases()[0][1])
    base.pop('sample_every_seconds')
    return [(name, dict(base, sample_at_seconds=values)) for name, values in
            [('selected', [0, 2, 5, 8]), ('empty', []), ('terminal', [9]), ('without_zero', [2, 5])]]


def evaluate(project):
    with Checks(project) as checks:
        for name, case in cases():
            checks.check('run/' + name, lambda c=case: checks.continuous(c))
            for at in (1, 3, 5, 8):
                checks.check(f'resume/{name}/{at}', lambda c=case, a=at: checks.resumed(c, a))
        base = cases()[0][1]
        for name, values in [('boolean', [True]), ('fraction', [1.5]), ('duplicate', [2, 2]),
                             ('unordered', [3, 2]), ('negative', [-1]), ('after_end', [10]),
                             ('not_array', '2'), ('null', None)]:
            checks.check('invalid/' + name, lambda v=values: checks.invalid(dict(base, sample_at_seconds=v)))
        checks.check('invalid/both_selectors', lambda: checks.invalid(dict(base, sample_every_seconds=1)))
        return checks.result(['documentation', 'selection_independent_of_physics', 'old_snapshot_compatibility'])
