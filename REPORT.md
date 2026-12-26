# Report: how fast does a post-quantum ratchet recover from a key theft?

**For study only. Do not use the code for real messages.**

## Question

After a one-time copy of one side's keys, how many later messages are readable, and how does that depend on chat pattern, message loss and piece size?

## Short answer

<!-- saved: answer -->
With 32-byte pieces, two people who take turns and no losses, a thief who copied one phone's keys, recorded all traffic and later gets a quantum computer can read a median of 127 later messages (166 or more in the worst 5% of thefts). It is 33 with 128-byte pieces, and 558 with 32-byte pieces if one side sends 90% of the messages. No message that the copied phone had already sent or read was readable in any of 100,352 simulated thefts.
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
Each combination has 16 conversations and 1,024 thefts. Thefts within one conversation are related, so small differences between entries mean nothing. For 32-byte pieces, taking turns without losses, the medians of the single conversations lie between 113 and 141. When one side sends 90%, they lie between 453 and 661.
<!-- end -->

**Two kinds of runs.** Real ML-KEM-768 in Python is slow. The large runs use a stand-in made from X25519, with the same sizes and the same steps. It plays the part of ML-KEM, so the simulator does not hand its private keys to the thief with the quantum computer. Real ML-KEM-768 runs are listed separately below. A set of conversations was run with both, and the counts were compared.

## Results

### Bytes against exposure

Taking turns, no losses, thief with a quantum computer.

<!-- saved: bytes -->
| Design | Average bytes added to a message | Largest addition to one message | Median of later messages read | Worst 5% |
|---|---:|---:|---:|---:|
| X25519 only | 0 | 0 | all | all |
| Whole key every 50 messages | 48 | 1,223 | 26 | 50 |
| 32-byte pieces | 33 | 38 | 127 | 166 |
| 64-byte pieces | 60 | 70 | 64 | 85 |
| 128-byte pieces | 116 | 135 | 33 | 42 |
| Whole key every message | 480 | 1,160 | 5 | 8 |
<!-- end -->

Small pieces keep every message small, and that is their purpose. For recovery alone, the whole key every 50 messages does better. It costs somewhat more on average, and some messages grow by more than a kilobyte. A network may then split them, and somebody who watches the traffic can see them.

### Chat pattern, loss and piece size

Median of later messages that the copied keys open. In brackets: the worst 5% read this many or more. Thief with a quantum computer.

<!-- saved: later -->
| Chat pattern | Lost | Whole key every 50 | 32-byte pieces | 64-byte pieces | 128-byte pieces | Whole key every message |
|---|---:|---:|---:|---:|---:|---:|
| Taking turns | 0% | 26 (50) | 127 (166) | 64 (85) | 33 (42) | 5 (8) |
| Taking turns | 5% | 28 (51) | 134 (174) | 67 (90) | 36 (46) | 6 (10) |
| Taking turns | 20% | 30 (58) | 165 (214) | 82 (112) | 44 (61) | 9 (16) |
| Taking turns | 50% | 47 (82) | 264 (369) | 144 (205) | 78 (112) | 19 (36) |
| One side sends 90% | 0% | 37 (79) | 558 (785) | 281 (436) | 155 (247) | 35 (75) |
| One side sends 90% | 5% | 38 (80) | 572 (795) | 297 (430) | 162 (258) | 35 (74) |
| One side sends 90% | 20% | 45 (105) | 708 (964) | 377 (534) | 201 (317) | 48 (95) |
| One side sends 90% | 50% | 84 (203) | 1,059 (1,437) | 545 (765) | 306 (473) | 69 (139) |
| Bursts | 0% | 45 (82) | 175 (246) | 116 (168) | 85 (135) | 65 (102) |
| Bursts | 5% | 46 (85) | 190 (268) | 121 (176) | 90 (142) | 64 (100) |
| Bursts | 20% | 57 (119) | 210 (291) | 137 (197) | 97 (154) | 65 (103) |
| Bursts | 50% | 101 (228) | 307 (431) | 177 (265) | 121 (183) | 71 (108) |
| One phone off for a day | 0% | 38 (93) | 180 (251) | 94 (132) | 42 (89) | 7 (52) |
| One phone off for a day | 5% | 41 (94) | 197 (259) | 104 (136) | 50 (93) | 8 (56) |
| One phone off for a day | 20% | 42 (88) | 220 (297) | 118 (176) | 63 (105) | 12 (59) |
| One phone off for a day | 50% | 55 (111) | 358 (491) | 202 (278) | 111 (159) | 29 (75) |
<!-- end -->

One exchange of a new secret needs messages in both directions. A one-sided chat is slow because the silent side sends few pieces. Losses slow the exchange down, but no single piece matters, so they never stop it.

With X25519 only, every later message stayed readable for this thief in every theft.

The average number of bytes that each design adds to a message, with all counters, piece numbers and authentication data:

<!-- saved: cost -->
| Chat pattern | Lost | Whole key every 50 | 32-byte pieces | 64-byte pieces | 128-byte pieces | Whole key every message |
|---|---:|---:|---:|---:|---:|---:|
| Taking turns | 0% | 48 | 33 | 60 | 116 | 480 |
| Taking turns | 50% | 71 | 32 | 59 | 112 | 483 |
| One side sends 90% | 0% | 41 | 24 | 42 | 82 | 488 |
| One side sends 90% | 50% | 55 | 24 | 43 | 86 | 479 |
| Bursts | 0% | 39 | 32 | 57 | 104 | 484 |
| Bursts | 50% | 59 | 32 | 58 | 106 | 476 |
| One phone off for a day | 0% | 34 | 33 | 57 | 121 | 359 |
| One phone off for a day | 50% | 67 | 31 | 57 | 112 | 503 |
<!-- end -->

### The thief without a quantum computer

The same measure for the thief who has only the copy and the recording, with 32-byte pieces.

<!-- saved: today -->
| Chat pattern | 0% lost | 5% lost | 20% lost | 50% lost |
|---|---:|---:|---:|---:|
| Taking turns | 2 (2) | 2 (4) | 2 (6) | 5 (14) |
| One side sends 90% | 11 (42) | 12 (40) | 16 (52) | 23 (72) |
| Bursts | 22 (39) | 21 (39) | 22 (41) | 22 (44) |
| One phone off for a day | 2 (45) | 2 (46) | 4 (49) | 8 (50) |
<!-- end -->

This is the recovery of X25519. It takes a message from the other side and an answer, so the chat pattern decides. The piece size hardly matters here.

### Earlier messages

No message that the copied phone had already sent or read could be opened in any run.

There is one exception by design. A phone must be able to open late messages, so it keeps the keys of messages it has missed, here for up to 1,000 received messages. A copy of the phone includes those keys. They open earlier messages that were lost or still on their way. The table shows how many, as an average for each theft, with 32-byte pieces.

<!-- saved: waiting -->
| Chat pattern | 0% lost | 5% lost | 20% lost | 50% lost |
|---|---:|---:|---:|---:|
| Taking turns | 0 | 21.7 | 85.6 | 217.9 |
| One side sends 90% | 0 | 20.5 | 84.5 | 209.6 |
| Bursts | 0 | 21.4 | 82.9 | 208.5 |
| One phone off for a day | 3.8 | 25.7 | 86.9 | 213.4 |
<!-- end -->

A shorter limit makes this smaller, and lets fewer late messages be read.

### Delay

A random sender for each message, 32-byte pieces, no losses.

<!-- saved: delay -->
Each line comes from 8 conversations and 512 thefts.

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
| The copied keys open exactly the messages they should, and stop where the new secret takes over | 268,330,572 answers of the exposure checker | 0 differ from the prediction |
| No message that the copied phone had already sent or read can be opened | 100,352 thefts | 0 opened |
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
5. DR 5.7 says that the chains of two epochs are kept at any time. The code in 5.5 clears old ones only when sending brings out a new key, not when receiving does. We use the alternative that 5.7 describes: the length of the previous chain is in the header, and old chains are closed.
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
- Most runs use the stand-in for ML-KEM. Real ML-KEM-768 was used in the smaller runs that the table of checks lists.
- Delay was measured for one chat pattern and one piece size only, and with fewer conversations than the large table.
- The runs shared a laptop with other work. Their times are not measurements of speed.

## Next steps

- Add the thief who also changes messages, and measure how the conversation notices.
- Try other sizes between 32 and 128 bytes, and pieces that grow when a chat is one-sided.
- Compare with a published implementation, message by message.
- Measure real chat patterns, with permission and without content.

## Versions

Python 3.13 (the image is fixed by its digest in [docker/Dockerfile](docker/Dockerfile)), kyber-py 1.2.0, cryptography 51.0.1, NumPy 2.5.5. All packages are fixed by hash in [docker/requirements.txt](docker/requirements.txt). The documents are the ML-KEM Braid revision 1, updated 2025-09-26, and the Double Ratchet revision 4, 2025-11-04.
