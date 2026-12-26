# A post-quantum messaging ratchet, and how fast it recovers from a key theft

**For study only. Do not use for real messages.**

This is a study model of a messaging ratchet that mixes fresh ML-KEM-768 secrets into a conversation, with a simulator that steals one side's keys and counts how many later messages stay readable.

![A message goes from Alice through two ratchets and a rough network to Bob, while a thief tries the copied keys on all recorded traffic](docs/architecture.svg)

- [Results](https://darshanc27.github.io/post-quantum-lab/pqc-messaging-ratchet/results.html)
- [The picture story: The Key That Keeps Changing](https://darshanc27.github.io/post-quantum-lab/pqc-messaging-ratchet/story.html)
- [The full report](REPORT.md)

## What it found

The thief here copies one phone's keys once, records all traffic, and later gets a quantum computer that breaks X25519. All numbers come from saved simulation runs.

<!-- saved: found -->
- **Smaller pieces mean a longer wait.** Taking turns, without losses, the copied keys opened a median of 123 later messages with 32-byte pieces, 66 with 64-byte pieces, 33 with 128-byte pieces and 5 with the whole key in every message. The pieces add 33, 60, 116 and 480 bytes to an average message.
- **The chat pattern matters as much as the piece size.** If one side sends 90% of the messages, 32-byte pieces leave 564 later messages readable instead of 123. Losing half of all messages makes it 267.
- **Pieces are for keeping every message small, not for speed.** Sending the whole key once every 50 messages recovered after a median of 25 messages at 48 bytes per message on average, but single messages grew by up to 1,223 bytes. With 32-byte pieces no message grew by more than 38 bytes.
- **X25519 alone never recovers from this thief.** In all 8,192 thefts without ML-KEM, every later message stayed readable. A thief without a quantum computer was shut out after a median of 2 messages when both sides take turns.
<!-- end -->

## Run it

You need Python 3 and Docker. Everything runs in containers with memory limits. No port is opened, and only making the image uses the internet.

```
python run.py tests     the tests, with a short live demo (a few minutes)
python run.py quick     every experiment at a small scale
python run.py demo      Alice, Bob and a mail relay in three containers
python run.py           everything at full scale (about 40 minutes on 4 processors)
```

A full run saves each finished part at once. If you stop it, the next start carries on from there.

## How it works

The numbers are those in the picture.

1. A chat script sends a message.
2. The KEM ratchet mixes a new secret into the message ratchet.
3. The ML-KEM-768 key goes to the chunker.
4. The chunker makes 32-byte pieces, with spares. It takes any 36 pieces to rebuild the key.
5. The message is encrypted with a key that is used once.
6. The network model adds delay, loss and wrong order.
7. Bob's ratchets rebuild the key and answer with ciphertext pieces.
8. A state-loss event copies one side's keys.
9. The exposure checker tries the copied keys on every recorded message.
10. The results show how many messages passed until the chat was private again.

The ML-KEM key pair is used in an unusual way: the ciphertext is made in two steps, so that its large first part can travel while the key is still on its way. The table of all [states and transitions](docs/states.md) shows what happens when any message never arrives.

## Tests

<!-- saved: tests -->
`python run.py tests`: 72 passed, 0 failed, 0 skipped. The list is in [results/tests.txt](results/tests.txt).
<!-- end -->

- Both sides derived the same keys in 100,000 random conversations, and none got stuck. Those used a quick stand-in for ML-KEM with the same sizes. Another set used real ML-KEM-768.
- The split ML-KEM-768 agreed with the `cryptography` package 10,000 times.
- With recovery turned off, the exposure checker opens every later message. This proves that it can read.
- Several tests break the ratchet on purpose and check that the fault is noticed. The same tests run on GitHub after every push.

## Limits

- It is not constant-time, Python can't reliably delete keys from memory, and nobody has reviewed it.
- The handshake, header encryption and group chats are left out. Every run starts from a secret made for that run.
- The thief copies the keys once and only listens. Staying on the phone, or changing messages, is not studied.
- Copied keys also open earlier messages that the phone never received, because a phone keeps the keys of late messages. The report counts these separately.
- The relay sees who writes when, and how much.
- [REPORT.md](REPORT.md) lists the places where this code reads the published documents in its own way.

## Layout

| Folder | What is in it |
|---|---|
| [ratchet](ratchet) | The protocol: message ratchet, KEM ratchet, chunker, split ML-KEM, packets. No network, clock or random source inside. |
| [sim](sim) | Chat patterns, network model, state-loss event, exposure checker and the long runs |
| [demo](demo) | The two phones, the relay and the check on its recording |
| [tests](tests) | The tests, one file for each stage |
| [results](results) | The saved runs |
| [tools](tools) | Makes the pages, the picture and the tables from the saved runs |
| [docs](docs) | The architecture picture and the state table |
| [docker](docker) | The image, with fixed versions and hashes |

## Standards and credits

- [The ML-KEM Braid Protocol](https://signal.org/docs/specifications/mlkembraid/), revision 1, by Rolfe Schmidt, designed by Graeme Connell and Rolfe Schmidt. The state machine follows this document. The code here is new and is not Signal's.
- [The Double Ratchet Algorithm](https://signal.org/docs/specifications/doubleratchet/), revision 4, by Trevor Perrin, Moxie Marlinspike and Rolfe Schmidt. It also describes the Sparse Post-Quantum Ratchet and the Triple Ratchet.
- [FIPS 203](https://csrc.nist.gov/pubs/fips/203/final) (ML-KEM), [RFC 7748](https://www.rfc-editor.org/rfc/rfc7748) (X25519), [RFC 5869](https://www.rfc-editor.org/rfc/rfc5869) (HKDF), [RFC 5297](https://www.rfc-editor.org/rfc/rfc5297) (AES-SIV).
- [kyber-py](https://github.com/GiacomoPope/kyber-py) by Giacomo Pope (MIT or Apache-2.0) does the arithmetic of the split ML-KEM. [cryptography](https://cryptography.io) (Apache-2.0 or BSD) is the independent library that it is compared with, and [NumPy](https://numpy.org) (BSD) does the arithmetic of the chunker.

This project is not connected with Signal, NIST or any of the authors above.

## Licence

[MIT](LICENSE)
