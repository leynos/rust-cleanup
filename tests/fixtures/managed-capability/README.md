# Synthetic compiler-free packet inputs

These inputs are invented host-free contract fixtures, not a qualification
receipt. No account, service, process, cgroup, compiler or hosted attempt was
created to generate them. Command vectors were collected from the actual fixed
command adapter with its execution boundary replaced; property output and
process/cgroup observations are explicitly synthetic. Tests independently
mutate identities, raw observations, command ordering and retirement evidence.
The actual hosted probe and downloaded API correspondence remain mandatory.

The result schema is version2: each command explicitly records captured or
discarded output. Only the four inspection commands retain bounded raw strings;
exit-only commands record null streams. The packet envelope and fixed command
vectors remain version1. Old result records cannot qualify under the new
contract. The actual failed version1 hosted packet remains failure evidence.
