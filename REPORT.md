# Report: how fast does a post-quantum ratchet recover from a key theft?

**For study only. Do not use the code for real messages.**

## Question

After a one-time copy of one side's keys, how many later messages are readable, and how does that depend on chat pattern, message loss and piece size?

## Short answer

<!-- saved: answer -->
<!-- end -->

## Method

**The conversation.** Alice and Bob each run two ratchets. The message ratchet is the Double Ratchet with X25519. The KEM ratchet follows the ML-KEM Braid document: over many messages, one side sends an ML-KEM-768 key in pieces, and the other side answers with a ciphertext in pieces. A Reed-Solomon code makes spare pieces, so any sufficient set rebuilds the whole. Each message is encrypted with AES-256-SIV under a key made from both ratchets.

**The network.** A simulator plays four chat patterns: taking turns, one side sends 90% of the messages, bursts of 1 to 20 messages, and one phone that is off for a day (100 messages in turns, then 50 from Alice that wait for Bob). It loses 0, 5, 20 or 50% of the messages and can delay them, which also changes their order.

**The designs.** Six are compared: X25519 only; the whole ML-KEM key once every 50 messages; pieces of 32, 64 and 128 bytes; and the whole key in every message. The "every 50" design is our own simple baseline.

**The theft.** At 32 moments in each conversation the whole state of one phone is copied, and then that of the other. The exposure checker gets the copy and a recording of all messages, including those that got lost on the way. It makes every key it can and tries to decrypt every message. There are two thieves:

- *Today*: has only the copy and the recording.
- *Later*: also has a quantum computer. The simulator plays it by handing over the private key behind every X25519 public key in the recording. ML-KEM-768 is assumed to hold.

**How the checker is checked.** For every message, the simulator separately works out from the times of the key changes whether the copy should open it. The two answers are compared for every message and theft. With recovery turned off, everything after the copy must be readable.

**Size.** Each combination has 8 conversations with 64 thefts each, so 512 thefts. Thefts within one conversation are related, so the entries are good to a few messages, not exact.

**Two kinds of runs.** Real ML-KEM-768 in Python is slow. The large runs use a stand-in made from X25519, with the same sizes, the same steps and no protection against a quantum computer. Real ML-KEM-768 runs are listed separately below. A set of conversations was run with both, and the counts were compared.

## Results

### Bytes against exposure

Taking turns, no losses, thief with a quantum computer.

<!-- saved: bytes -->
<!-- end -->

Small pieces keep every message small, and that is their purpose. For recovery alone, the whole key every 50 messages does better at a similar average cost, but some messages grow by more than a kilobyte. A network may then split them, and somebody who watches the traffic can see them.

### Chat pattern, loss and piece size

Median of later messages that the copied keys open. In brackets: the worst 5% read this many or more. Thief with a quantum computer.

<!-- saved: later -->
<!-- end -->

One exchange of a new secret needs messages in both directions. A one-sided chat is slow because the silent side sends few pieces. Losses slow the exchange down, but no single piece matters, so they never stop it.

With X25519 only, every later message stayed readable for this thief in every theft.

### The thief without a quantum computer

The same measure for the thief who has only the copy and the recording, with 32-byte pieces.

<!-- saved: today -->
<!-- end -->

This is the recovery of X25519. It takes a message from the other side and an answer, so the chat pattern decides. The piece size hardly matters here.

### Earlier messages

No message that the copied phone had already sent or read could be opened in any run.

There is one exception by design. A phone must be able to open late messages, so it keeps the keys of messages it has missed, here for up to 1,000 received messages. A copy of the phone includes those keys. They open earlier messages that were lost or still on their way. The table shows how many, as an average for each theft, with 32-byte pieces.

<!-- saved: waiting -->
<!-- end -->

A shorter limit makes this smaller, and lets fewer late messages be read.

### Delay

A random sender for each message, 32-byte pieces, no losses.

<!-- saved: delay -->
<!-- end -->

### Checks

<!-- saved: checks -->
<!-- end -->

<!-- saved: tests -->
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
