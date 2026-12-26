"""Makes docs/architecture.svg. The numbers are the ten steps of the data flow."""
from archkit import diagram


def make():
    return diagram(
        "A message goes from Alice through two ratchets and a rough network to Bob, while a thief tries copied keys on everything",
        nodes={"script": (0, 0, "Chat script", "Says who sends the next message"), "little": (1, 0, "Message ratchet", "A new key for every message; X25519 inside"),
               "lock": (2, 0, "Encryption", "One key for one message, then deleted"), "net": (3, 0, "Network model", "Loss, delay, wrong order"),
               "loss": (0, 1, "State-loss event", "Copies one side's keys, once"), "kem": (1, 1, "KEM ratchet", "ML-KEM-768, eleven states"),
               "chunker": (2, 1, "Chunker", "32-byte pieces, with spares"), "bob": (3, 1, "Bob", "The same two ratchets, on the other side"),
               "checker": (0, 2, "Exposure checker", "Tries the copied keys on all recorded traffic"), "results": (1, 2, "Results", "Messages until the chat is private again")},
        edges=[("script", "little", "1"), ("kem", "little", "2"), ("kem", "chunker", "3"), ("chunker", "lock", "4"), ("little", "lock", "5"), ("lock", "net", "6"),
               ("net", "bob", "7"), ("bob", "net", "7"), ("script", "loss", "8"), ("loss", "checker", "9"), ("checker", "results", "10")],
        zones=[("Alice", 0, 0, 2, 1), ("Bob", 3, 1, 3, 1)])
