"""Domain-separate decision streams from the deal, including matched evaluations."""

from hashlib import blake2s


def decision_seed(tournament, hand, event_index):
    # The policy never receives the tournament seed used to generate private cards.
    context = f"{tournament}/{hand}/{event_index}".encode("ascii")
    return blake2s(context, person=b"RCpolicy", digest_size=16).digest()
