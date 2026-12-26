# States and transitions of the KEM ratchet

This file is made from `ratchet/braid.py` by `python tools/states.py`. A test checks that both agree. The names and the
numbers are those of the [ML-KEM Braid specification](https://signal.org/docs/specifications/mlkembraid/), section 2.5.

In every epoch one side owns the key pair and the other answers. After transition 5 the owner becomes the answering side
of the next epoch. After transition 13 the answering side becomes the owner.

## States

| State | Side | Sends with each message | Private material it holds |
|---|---|---|---|
| KeysUnsampled | owner of the key | Hdr, piece 0 (makes the key pair) | authenticator keys |
| KeysSampled | owner of the key | Hdr, next piece | private ML-KEM key, authenticator keys |
| HeaderSent | owner of the key | Ek, next piece | private ML-KEM key, authenticator keys |
| Ct1Received | owner of the key | EkCt1Ack, next piece | private ML-KEM key, authenticator keys |
| EkSentCt1Received | owner of the key | nothing | private ML-KEM key, authenticator keys |
| NoHeaderReceived | answers | nothing | authenticator keys |
| HeaderReceived | answers | Ct1, piece 0 (makes the secret and part 1) | authenticator keys |
| Ct1Sampled | answers | Ct1, next piece | encapsulation secret, authenticator keys |
| EkReceivedCt1Sampled | answers | Ct1, next piece | encapsulation secret, authenticator keys |
| Ct1Acknowledged | answers | nothing | encapsulation secret, authenticator keys |
| Ct2Sampled | answers | Ct2, next piece | authenticator keys |

## Transitions

| Number | In state | What happens | Next state |
|---|---|---|---|
| 1 | KeysUnsampled | sends: makes a new key pair and sends the first header piece | KeysSampled |
| 2 | KeysSampled | receives the first Ct1 piece, so the header has arrived | HeaderSent |
| 3 | HeaderSent | receives the Ct1 piece that completes ciphertext part 1 | Ct1Received |
| 4 | Ct1Received | receives the first Ct2 piece, so the key has arrived | EkSentCt1Received |
| 5 | EkSentCt1Received | receives the Ct2 piece that completes part 2; decapsulates and hands out the new secret | NoHeaderReceived |
| 6 | NoHeaderReceived | receives the Hdr piece that completes the header | HeaderReceived |
| 7 | HeaderReceived | sends: makes the new secret and part 1, hands out the secret, sends the first Ct1 piece | Ct1Sampled |
| 8 | Ct1Sampled | receives EkCt1Ack while key pieces are still missing | Ct1Acknowledged |
| 9 | Ct1Sampled | receives EkCt1Ack with the last missing key piece; makes part 2 | Ct2Sampled |
| 10 | Ct1Sampled | receives Ek with the last missing key piece | EkReceivedCt1Sampled |
| 11 | Ct1Acknowledged | receives EkCt1Ack with the last missing key piece; makes part 2 | Ct2Sampled |
| 12 | EkReceivedCt1Sampled | receives EkCt1Ack; makes part 2 | Ct2Sampled |
| 13 | Ct2Sampled | receives a message of the next epoch, so part 2 has arrived | KeysUnsampled |

Anything else leaves the state as it is, apart from collecting a piece. A message of an older epoch is ignored by the KEM
ratchet, though its text can still be read. A message of an epoch that can't have started yet is refused.

If a whole field fits in one piece (the "whole key" design, 1,152 bytes a piece), transitions 2 and 3 happen on the same
message, and so do 4 and 5.

## What if the next message never comes?

| Waiting for | What the other side does meanwhile |
|---|---|
| the header (NoHeaderReceived) | sends header pieces with every message, new spare ones each time |
| a first Ct1 piece (KeysSampled) | sends Ct1 pieces with every message until it sees EkCt1Ack |
| the rest of Ct1 (HeaderSent) | the same |
| the key (Ct1Sampled, Ct1Acknowledged) | sends key pieces with every message until it sees a Ct2 piece |
| EkCt1Ack (EkReceivedCt1Sampled) | says EkCt1Ack with every message until it sees a Ct2 piece |
| Ct2 (Ct1Received, EkSentCt1Received) | sends Ct2 pieces with every message until it sees the next epoch |
| the next epoch (Ct2Sampled) | shows the new epoch in every message |

So no single message matters. Any new message that arrives moves the exchange on, and nothing waits for one that was lost.
