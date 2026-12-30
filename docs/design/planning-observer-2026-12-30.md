# Combined planning observations on 30 December 2026

Roadmap 4.2.2 M1a, PR138. The source was
`1c64a2c3702ee77890523546e8102d625a212f84`. Its runtime matched PR137
`23fc046352721a39e98ea5eeb6ae0cff50ee29cf`. The probe and its tests matched
`1dbe78d38465a0a882e795f056e625afc0d3c9c1`. The first join at b6784375 passed
the three controls below. PR137 then added a test for the busy lock case.
Repeat all observations on the joined subject before crediting it.

## Observations

All seven local gates passed on the joined subject. The two-worker suite
reported 4149 passes, 815 skips and 11 snapshots. It included all four cases
from `tests/test_planning_listings.py`, including generated whole-target
selection and both layout variants of the extra walk. The control replay ran
the following node in three independent private source exports on ibara with
Python 3.14, local imports and bytecode writes disabled.

```sh
python -m pytest -q tests/test_planning_listings.py::test_inventory_observer_detects_an_extra_walk_of_one_target
```

Each row ran the original, the fault and the restored source. Each run covered
legacy and per-unit fixtures. The unmodified and restored runs passed both
cases. Both faulty cases failed at the stated assertion.

| Fault                                                     | Failed assertion                                             | Original, fault and restored seconds |
| --------------------------------------------------------- | ------------------------------------------------------------ | ------------------------------------ |
| Walk the first target in the common sweep before planning | Unexpected admission listings                                | 8.18, 7.13, 5.30                     |
| Set the inventory call count to one on every visit        | The mutant repeats exactly one target                        | 5.73, 4.89, 5.96                     |
| Count the second call without visiting directories        | The duplicate is a real walk confined to its original target | 3.92, 4.44, 5.40                     |

The first fault had passed a relative comparison in rehearsal because both
paths performed the extra work. Absolute counts now constrain the admission and
ordinary planning paths independently. The second and third faults separate
wrapper calls from physical listing observations. Each probe checked the loaded
modules, both accepted targets and the end of planning.

The subprocesses exited before comparison. The restored test, probe, sweep,
activity and preview files matched the source byte for byte. Temporary exports
remain under the evidence lease for review. The fixtures are disposable and the
command ran in preview. These times include test startup. They cannot qualify
removal cost, contention, native process scheduling or managed writers.
