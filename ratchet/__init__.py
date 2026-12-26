"""A post-quantum messaging ratchet. For study only: never use it for real messages.

Every function in this package is pure. It takes the old state and an input (random bytes included) and returns the new
state and an output. Nothing here reads a clock, a network, a file or a random source.
"""
