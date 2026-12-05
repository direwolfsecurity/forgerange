"""Network map exercises (Learn pack type "netmap").

Two modes, both written as data in the learn repo (packs/netmap/<id>/map.json):

- read:  a map of a small network. Addresses are rolled again for every
         try. Students answer questions about it ("you are PC-2, what is
         your default gateway?") by typing, picking or clicking a device.
- build: students drag parts (router, firewall, switches, hosts) into
         zones (outside, DMZ, inside ...) and cable them. Goals are fixed
         rule kinds that ForgeRange checks.

Standard library only, and nothing imported from the rest of ForgeRange,
so scripts/netmap_exercise.py export-kit can copy it to the learn repo
(tools/netmapkit/) for authors to run real tries.
"""
