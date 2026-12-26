# Report: how fast does a post-quantum ratchet recover from a key theft?

**For study only. Do not use the code for real messages.**

## Question

After a one-time copy of one side's keys, how many later messages are readable, and how does that depend on chat pattern, message loss and piece size?

## Short answer

<!-- saved: answer -->
With 32-byte pieces, two people who take turns and no losses, a thief who copied one phone's keys, recorded all traffic and later gets a quantum computer can read a median of 123 later messages (166 or more in the worst 5% of thefts). It is 33 with 128-byte pieces, and 564 with 32-byte pieces if one side sends 90% of the messages. No message that the copied phone had already sent or read was readable in any of 51,200 simulated thefts.
<!-- end -->

## Method

**The conversation.** Alice and Bob each run two ratchets. The message ratchet is the Double Ratchet with X25519. The KEM ratchet follows the ML-KEM Braid document: over many messages, one side sends an ML-KEM-768 key in pieces, and the other side answers with a ciphertext in pieces. A Reed-Solomon code makes spare pieces, so any sufficient set rebuilds the whole. Each message is encrypted with AES-256-SIV under a key made from both ratchets.

**The network.** A simulator plays four chat patterns: taking turns, one side sends 90% of the messages, bursts of 1 to 20 messages, and one phone that is off for a day (100 messages in turns, then 50 from Alice that wait for Bob). It loses 0, 5, 20 or 50% of the messages and can delay them, which also changes their order.

**The designs.** Six are compared: X25519 only; the whole ML-KEM key once every 50 messages; pieces of 32, 64 and 128 bytes; and the whole key in every message. The "every 50" design is our own simple baseline.

**The theft.** At 32 moments in each conversation the whole state of one phone is copied, and then that of the other. The exposure checker gets the copy and a recording of all messages, including those that got lost on the way. It makes every key it can and tries to decrypt every message. There are two thieves:

- *Today*: has only the copy and the recording.
- *Later*: also has a quantum computer. The simulator plays it by handing over the private key behind every X25519 public key in the recording. ML-KEM-768 is assumed to hold.

**How the checker is checked.** For every message, the simulator separately works out from the times of the key changes whether the copy should open it. The two answers are compared for every message and theft. With recovery turned off, everything after the copy must be readable.

**Size.**

<!-- saved: spread -->
Each combination has 8 conversations and 512 thefts. Thefts within one conversation are related, so small differences between entries mean nothing. For 32-byte pieces, taking turns without losses, the medians of the single conversations lie between 113 and 141. When one side sends 90%, they lie between 479 and 661.
<!-- end -->

**Two kinds of runs.** Real ML-KEM-768 in Python is slow. The large runs use a stand-in made from X25519, with the same sizes, the same steps and no protection against a quantum computer. Real ML-KEM-768 runs are listed separately below. A set of conversations was run with both, and the counts were compared.

## Results

### Bytes against exposure

Taking turns, no losses, thief with a quantum computer.

<!-- saved: bytes -->
| Design | Average bytes added to a message | Largest addition to one message | Median of later messages read | Worst 5% |
|---|---:|---:|---:|---:|
| X25519 only | 0 | 0 | all | all |
| Whole key every 50 messages | 48 | 1,223 | 25 | 49 |
| 32-byte pieces | 33 | 38 | 123 | 166 |
| 64-byte pieces | 60 | 70 | 66 | 85 |
| 128-byte pieces | 116 | 135 | 33 | 42 |
| Whole key every message | 480 | 1,160 | 5 | 8 |
<!-- end -->

Small pieces keep every message small, and that is their purpose. For recovery alone, the whole key every 50 messages does better. It costs somewhat more on average, and some messages grow by more than a kilobyte. A network may then split them, and somebody who watches the traffic can see them.

### Chat pattern, loss and piece size

Median of later messages that the copied keys open. In brackets: the worst 5% read this many or more. Thief with a quantum computer.

<!-- saved: later -->
| Chat pattern | Lost | Whole key every 50 | 32-byte pieces | 64-byte pieces | 128-byte pieces | Whole key every message |
|---|---:|---:|---:|---:|---:|---:|
| Taking turns | 0% | 25 (49) | 123 (166) | 66 (85) | 33 (42) | 5 (8) |
| Taking turns | 5% | 29 (51) | 136 (176) | 67 (91) | 37 (46) | 6 (10) |
| Taking turns | 20% | 32 (59) | 164 (214) | 82 (111) | 44 (61) | 9 (16) |
| Taking turns | 50% | 44 (82) | 267 (370) | 147 (209) | 81 (116) | 18 (36) |
| One side sends 90% | 0% | 37 (77) | 564 (762) | 282 (427) | 161 (246) | 37 (75) |
| One side sends 90% | 5% | 39 (81) | 593 (811) | 298 (446) | 161 (266) | 33 (77) |
| One side sends 90% | 20% | 48 (104) | 668 (1,003) | 364 (534) | 194 (319) | 48 (94) |
| One side sends 90% | 50% | 82 (203) | 1,086 (1,457) | 553 (768) | 307 (462) | 67 (145) |
| Bursts | 0% | 45 (82) | 176 (246) | 116 (167) | 86 (134) | 64 (103) |
| Bursts | 5% | 46 (85) | 192 (267) | 119 (176) | 90 (143) | 60 (98) |
| Bursts | 20% | 54 (116) | 207 (298) | 136 (200) | 96 (155) | 65 (100) |
| Bursts | 50% | 101 (226) | 307 (431) | 181 (265) | 125 (182) | 72 (107) |
| One phone off for a day | 0% | 38 (94) | 182 (252) | 94 (133) | 41 (89) | 7 (52) |
| One phone off for a day | 5% | 41 (94) | 197 (258) | 103 (136) | 48 (93) | 7 (56) |
| One phone off for a day | 20% | 42 (87) | 224 (300) | 116 (170) | 64 (103) | 12 (59) |
| One phone off for a day | 50% | 56 (113) | 364 (503) | 207 (281) | 116 (161) | 32 (75) |
<!-- end -->

One exchange of a new secret needs messages in both directions. A one-sided chat is slow because the silent side sends few pieces. Losses slow the exchange down, but no single piece matters, so they never stop it.

With X25519 only, every later message stayed readable for this thief in every theft.

The average number of bytes that each design adds to a message, with all counters, piece numbers and authentication data:

<!-- saved: cost -->
| Chat pattern | Lost | Whole key every 50 | 32-byte pieces | 64-byte pieces | 128-byte pieces | Whole key every message |
|---|---:|---:|---:|---:|---:|---:|
| Taking turns | 0% | 48 | 33 | 60 | 116 | 480 |
| Taking turns | 50% | 72 | 32 | 59 | 112 | 482 |
| One side sends 90% | 0% | 41 | 24 | 43 | 83 | 502 |
| One side sends 90% | 50% | 53 | 25 | 44 | 86 | 489 |
| Bursts | 0% | 39 | 32 | 57 | 104 | 491 |
| Bursts | 50% | 61 | 33 | 58 | 106 | 484 |
| One phone off for a day | 0% | 34 | 33 | 57 | 121 | 358 |
| One phone off for a day | 50% | 70 | 31 | 57 | 109 | 509 |
<!-- end -->

### The thief without a quantum computer

The same measure for the thief who has only the copy and the recording, with 32-byte pieces.

<!-- saved: today -->
| Chat pattern | 0% lost | 5% lost | 20% lost | 50% lost |
|---|---:|---:|---:|---:|
| Taking turns | 2 (2) | 2 (4) | 2 (6) | 5 (14) |
| One side sends 90% | 11 (42) | 12 (43) | 16 (54) | 21 (74) |
| Bursts | 22 (40) | 21 (37) | 21 (40) | 23 (46) |
| One phone off for a day | 2 (42) | 2 (47) | 4 (49) | 8 (53) |
<!-- end -->

This is the recovery of X25519. It takes a message from the other side and an answer, so the chat pattern decides. The piece size hardly matters here.

### Earlier messages

No message that the copied phone had already sent or read could be opened in any run.

There is one exception by design. A phone must be able to open late messages, so it keeps the keys of messages it has missed, here for up to 1,000 received messages. A copy of the phone includes those keys. They open earlier messages that were lost or still on their way. The table shows how many, as an average for each theft, with 32-byte pieces.

<!-- saved: waiting -->
| Chat pattern | 0% lost | 5% lost | 20% lost | 50% lost |
|---|---:|---:|---:|---:|
| Taking turns | 0 | 22.9 | 83.0 | 216.0 |
| One side sends 90% | 0 | 21.1 | 83.0 | 206.5 |
| Bursts | 0 | 20.8 | 80.8 | 205.6 |
| One phone off for a day | 3.4 | 25.9 | 84.5 | 216.8 |
<!-- end -->

A shorter limit makes this smaller, and lets fewer late messages be read.

### Delay

A random sender for each message, 32-byte pieces, no losses.

<!-- saved: delay -->
| Average delay, in messages | Median (worst 5%), thief with a quantum computer | Median (worst 5%), thief without | Earlier messages still on their way, average |
|---|---:|---:|---:|
| none | 137 (178) | 4 (9) | 0.0 |
| 2 | 149 (199) | 6 (13) | 1.0 |
| 10 | 192 (257) | 11 (23) | 5.1 |
| 50 | 307 (424) | 21 (44) | 24.8 |
<!-- end -->

### Checks

<!-- saved: checks -->
| Check | Size | Result |
|---|---|---|
| Random conversations with the quick stand-in for ML-KEM: both sides have the same keys, none gets stuck | 100,000 conversations, 5,504,857 messages | 0 with different keys, 0 stuck |
| The same with real ML-KEM-768 | 2,000 conversations, 110,562 messages | 0 with different keys, 0 stuck |
| The split ML-KEM-768 agrees with the cryptography package, in both directions and for damaged ciphertexts | 10,000 fresh keys | 10,000 agree |
| Altered messages are noticed, and the conversation goes on | 18,506 altered messages | 0 missed |
| The copied keys open exactly the messages they should, and stop where the new secret takes over | 137,127,484 answers of the exposure checker | 0 differ from the prediction |
| No message that the copied phone had already sent or read can be opened | 51,200 thefts | 0 opened |
| Real ML-KEM-768 and the stand-in give the same counts for the same conversation | 12 conversations run twice | 12 equal |
| Live demo with three containers: the relay's recording holds no plain text | 260 messages, 30,786 bytes recorded | 0 texts found |
<!-- end -->

<!-- saved: tests -->
`python run.py tests`: 72 passed, 0 failed, 0 skipped. The list is in [results/tests.txt](results/tests.txt).
<!-- end -->

## Where this code differs from the documents

These are places where we could not follow the text to the letter, or where the text leaves a choice. We may have misread some of them. "Braid" is the ML-KEM Braid document, "DR" the Double Ratchet document. Tests show the first three.

1. Braid 1.2.1 writes the hash of the key as SHA3-256(seed ‖ vector). FIPS 203 sends the key as vector ‖ seed and hashes that. With the order as written, a standard library gets a different secret. We hash vector ‖ seed.
2. Braid 2.5 lets `Receive` return the reader's own epoch minus one. For a late message this is not the epoch that the sender used, although section 1.1 asks for that. We take the epoch from the message.
3. DR 5.6 skips message keys until the counter equals the message's own number and then steps once more. With counters that start at 1, that gives the key of the next message. We skip to the one before.
4. DR 7.2 repeats the text for starting the chains in the entry for `KDF_SCKA_CK`. We use the chain key as input, and "Chain Step" with the counter as the label.
5. DR 5.5 says that the keys of two epochs are kept, but the code clears only one epoch, and only when sending makes a new key. We use the alternative of DR 5.7: the length of the previous chain is in the header, and old chains are closed.
6. Braid 2.3 defines a message type `Ct1Ack` that no state sends. We left it out.
7. If a whole field fits in one piece, the code in Braid 2.5 waits for one more piece. We check at once.
8. Braid leaves the details of the Reed-Solomon code open. We use the polynomial 0x1100B, the piece number as the point, and big-endian symbols.

Other choices: AES-256-SIV as the cipher, which is one of the two kinds that DR recommends; our own labels for key derivation; Bob may write first; at most 1,000 skipped messages at a time and 1,000 stored keys.

## Limits

- The code is not constant-time, Python can't reliably delete keys from memory, and nobody has reviewed it.
- The handshake that starts a conversation is left out, and so are header encryption and group chats. Every run starts from a secret made for that run.
- If a tag inside the exchange fails, the message is refused and the exchange waits for good pieces. Braid asks for a new session, which we do not have.
- The thief copies the keys once and only listens. A thief who stays on the phone, or who answers with the copied keys, was not studied.
- The recording shows who writes when, and how much. The ratchet does not hide that.
- The chat patterns are invented. The results count messages, not minutes.
- The runs shared a laptop with other work. Their times are not measurements of speed.

## Next steps

- Add the thief who also changes messages, and measure how the conversation notices.
- Try other sizes between 32 and 128 bytes, and pieces that grow when a chat is one-sided.
- Compare with a published implementation, message by message.
- Measure real chat patterns, with permission and without content.

## Versions

Python 3.13 (the image is fixed by its digest in [docker/Dockerfile](docker/Dockerfile)), kyber-py 1.2.0, cryptography 51.0.1, NumPy 2.5.5. All packages are fixed by hash in [docker/requirements.txt](docker/requirements.txt). The documents are the ML-KEM Braid revision 1, updated 2025-09-26, and the Double Ratchet revision 4, 2025-11-04.
