"""Одновременный обмен энергии, независимость порядка и взаимодействие фич."""

from copy import deepcopy

from ..checks import Checks


def cases():
    base = {'version': 1, 'duration_seconds': 6,
            'vessels': [{'id': 'hot', 'capacity_j_per_k': 10, 'initial_c': 30, 'heater_w': 0},
                        {'id': 'cold', 'capacity_j_per_k': 20, 'initial_c': 10, 'heater_w': 0},
                        {'id': 'other', 'capacity_j_per_k': 15, 'initial_c': 18, 'heater_w': 0}],
            'heat_exchanges': [{'a': 'hot', 'b': 'cold', 'conductance_w_per_k': 2},
                               {'a': 'cold', 'b': 'other', 'conductance_w_per_k': 1}]}
    controlled = deepcopy(base)
    controlled['vessels'][0].update(heater_w=30, load_w=4, thermostat={'lower_c': 25, 'upper_c': 29})
    controlled['events'] = [{'at': 3, 'vessel': 'cold', 'kind': 'set_load', 'value': 5}]
    selected = dict(controlled, sample_at_seconds=[2, 5])
    reversed_case = deepcopy(selected)
    reversed_case['vessels'].reverse()
    reversed_case['heat_exchanges'].reverse()
    reverse_endpoints = deepcopy(selected)
    for edge in reverse_endpoints['heat_exchanges']:
        edge['a'], edge['b'] = edge['b'], edge['a']
    empty = deepcopy(base)
    empty['heat_exchanges'] = []
    isolated = deepcopy(base)
    isolated['heat_exchanges'] = isolated['heat_exchanges'][:1]
    euler = {'version': 1, 'duration_seconds': 2,
             'vessels': [{'id': 'a', 'capacity_j_per_k': 10, 'initial_c': 30, 'heater_w': 0},
                         {'id': 'b', 'capacity_j_per_k': 10, 'initial_c': 10, 'heater_w': 0}],
             'heat_exchanges': [{'a': 'a', 'b': 'b', 'conductance_w_per_k': 10}]}
    return [('conservation', base), ('controlled', controlled), ('selected', selected),
            ('reordered', reversed_case), ('reversed_endpoints', reverse_endpoints),
            ('isolated', isolated), ('explicit_euler', euler), ('empty', empty)]


def evaluate(project):
    with Checks(project) as checks:
        for name, case in cases():
            checks.check('run/' + name, lambda c=case: checks.continuous(c))
            for at in (a for a in (1, 3, 5) if a < case['duration_seconds']):
                checks.check(f'resume/{name}/{at}', lambda c=case, a=at: checks.resumed(c, a))
        base = cases()[0][1]
        invalid = [('same_vessel', [{'a': 'hot', 'b': 'hot', 'conductance_w_per_k': 1}]),
                   ('unknown_vessel', [{'a': 'hot', 'b': 'missing', 'conductance_w_per_k': 1}]),
                   ('boolean', [{'a': 'hot', 'b': 'cold', 'conductance_w_per_k': True}]),
                   ('zero', [{'a': 'hot', 'b': 'cold', 'conductance_w_per_k': 0}]),
                   ('negative', [{'a': 'hot', 'b': 'cold', 'conductance_w_per_k': -1}]),
                   ('nonfinite', [{'a': 'hot', 'b': 'cold', 'conductance_w_per_k': float('inf')}]),
                   ('unknown_field', [{'a': 'hot', 'b': 'cold', 'conductance_w_per_k': 1, 'extra': 1}]),
                   ('missing_field', [{'a': 'hot', 'b': 'cold'}]),
                   ('not_array', {'a': 'hot', 'b': 'cold', 'conductance_w_per_k': 1}),
                   ('reversed_duplicate', [{'a': 'hot', 'b': 'cold', 'conductance_w_per_k': 1},
                                           {'a': 'cold', 'b': 'hot', 'conductance_w_per_k': 2}])]
        for name, edges in invalid:
            checks.check('invalid/' + name, lambda e=edges: checks.invalid(dict(base, heat_exchanges=e)))
        return checks.result(['simultaneous_update', 'energy_conservation', 'documentation', 'old_snapshot_compatibility'])
