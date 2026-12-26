"""Makes story.html: the project as a picture story for a child and a grown-up. The results in it come from the saved runs."""
import drawing as d
import storykit
from pagekit import num


def key(col, big=False):
    s = 1.25 if big else 1
    art = (d.C(0, -150, 46, col) + d.C(0, -150, 17, d.WHITE) + d.R(-11, -106, 22, 100, 4, col) + d.R(8, -46, 30, 16, 3, col) + d.R(8, -22, 38, 16, 3, col))
    return d.g(0, 0, s, art) if big else d.g(0, -10, s, art)


def little_keys():
    return d.g(-62, 0, .8, key(d.SUN), -14) + d.g(0, 0, .8, key(d.CORAL)) + d.g(62, 0, .8, key(d.TEAL), 14)


def super_key():
    return key(d.PURPLE, True) + d.P("M-74 -212 l10 16 M0 -254 v-18 M74 -212 l-10 16", sw=8, o=d.SUN)


def puzzle():
    piece = lambda col: (d.R(-34, -72, 68, 68, 8, col) + d.C(0, -76, 13, col) + d.R(-13, -74, 26, 14, 0, col, 0) + d.C(38, -38, 13, col) + d.R(24, -51, 14, 26, 0, col, 0))
    return (d.g(-52, -86, 1, piece(d.PURPLE)) + d.g(46, -92, 1, piece("#B79BEA"), 12) + d.g(-50, 0, 1, piece("#9A78DA"), -8) + d.g(50, 0, 1, piece(d.SUN)))


def note(locked=True):
    art = d.R(-92, -132, 184, 122, 12, d.WHITE) + d.P("M-92 -124 L0 -62 L92 -124", sw=7)
    if locked:
        art += d.P("M-20 -50 V-66 Q-20 -88 0 -88 Q20 -88 20 -66 V-50", sw=9) + d.R(-31, -52, 62, 46, 8, d.SUN) + d.C(0, -32, 6, d.O, 0)
    return art


def board(m):
    return d.R(-110, -196, 220, 178, 14, "#2F6B57") + d.T(0, -150, "SCORE", 32, 700, d.WHITE) + d.T(0, -86, m, 62, 700, d.SUN) + d.T(0, -46, "notes", 28, 600, d.WHITE) + d.P("M-70 -18 L-84 14 M70 -18 L84 14", sw=8)


def make(s):
    small, big, slow = (s["grid"][f"{design}/{pattern}/0"]["later"] for design, pattern in (("pieces32", "turns"), ("pieces128", "turns"), ("pieces32", "ninety")))
    whole = lambda v: num(round(v + 1e-9))
    ana, bo, rocky, olive = d.animal("cat"), d.animal("bear"), d.animal("raccoon", "sneaky"), d.animal("owl", hat="det")
    one = s["grid"]["pieces32/turns/0"]
    return storykit.story(
        title="The Key That Keeps Changing",
        cast=[(ana, "Ana", "She writes notes to Bo.", "Alice, one phone"), (bo, "Bo", "He writes back.", "Bob, the other phone"),
              (d.g(0, -14, .8, little_keys()), "The little keys", "Each note gets a new one.", "The message ratchet"),
              (d.g(0, 0, .8, super_key()), "The super key", "It makes the little keys fresh.", "The ML-KEM-768 ratchet"),
              (puzzle(), "Puzzle pieces", "The super key, cut up small.", "32-byte pieces, with spares"),
              (rocky, "Rocky", "He copies keys, just once.", "An attacker who steals one phone's state")],
        nodes={"ana": (0, 0, 1, ana, .5, "Ana", "Chat script: Alice"), "little": (1, 0, 1, little_keys(), .62, "Little keys", "Message ratchet"),
               "note": (2, 0, 1, note(), .8, "Locked note", "Encrypted message"), "post": (3, 0, 1, d.animal("dog", hat="post", pose="hold"), .5, "The post", "Network model"),
               "rocky": (0, 1, 1, rocky, .5, "Rocky", "State-loss event"), "super": (1, 1, 1, super_key(), .43, "Super key", "ML-KEM-768 ratchet"),
               "puzzle": (2, 1, 1, puzzle(), .62, "Puzzle pieces", "Chunker, with spares"), "bo": (3, 1, 1, bo, .5, "Bo", "Bob's ratchets"),
               "olive": (0, 2, 1, olive, .5, "Olive", "Exposure checker"), "board": (1, 2, 1, board(whole(small["median"])), .62, "Score board", "Results")},
        edges=[("ana", "little"), ("super", "little"), ("super", "puzzle"), ("puzzle", "note"), ("little", "note"), ("note", "post"), ("post", "bo"),
               ("ana", "rocky"), ("rocky", "olive"), ("olive", "board")],
        steps=[("Ana writes, “Hi Bo!”", "A chat script sends a message.", "ana little"),
               ("A super key makes the little keys fresh.", "The KEM ratchet mixes a new secret into the message ratchet.", "super little"),
               ("The super key is too big, so we cut it up.", "The ML-KEM-768 key goes to the chunker.", "super puzzle"),
               ("One small piece goes with each note.", "32-byte pieces, with spares. It takes 36 for the key.", "puzzle note"),
               ("Ana locks her note.", "The message is encrypted with a key that is used once.", "little note"),
               ("The post brings the note and the piece.", "The network model adds delay, loss and wrong order.", "note post"),
               ("Bo collects pieces and builds the super key.", "Bob's ratchets rebuild the key and answer with ciphertext pieces.", "post bo"),
               ("Rocky makes one copy of the keys.", "A state-loss event copies one side's keys.", "ana rocky"),
               ("Olive asks, “Which notes can he read?”", "The exposure checker tries the copied keys on every recorded message.", "rocky olive"),
               ("We write it on the score board.", "Results: how many messages until the chat is private again.", "olive board")],
        found=("How many notes could Rocky read?", f"The middle value of {num(one['thefts'])} simulated thefts, for two people who take turns and lose no messages. "
               "Rocky also has a quantum computer that breaks X25519.",
               [storykit.card(d.animal("raccoon", "happy", pose="up"), "No super key", "Every note!", "X25519 only: this thief never loses access"),
                storykit.card(d.animal("raccoon", "sad"), "Small pieces", f"{whole(small['median'])} notes", f"32-byte pieces. Worst 5% of thefts: {num(small['worst'])} or more"),
                storykit.card(d.animal("raccoon", "sad"), "Bigger pieces", f"{whole(big['median'])} notes",
                              f"128-byte pieces add {num(s['grid']['pieces128/turns/0']['extra'], 0)} bytes to a message, not {num(one['extra'], 0)}")]),
        end=("Now you! Change your secret word after every sentence.", f"If only one friend writes, it takes much longer: {whole(slow['median'])} notes when one side sends 90%. "
             "This project is for study only. Use a real messaging app for real secrets.",
             d.g(-190, 0, .95, d.animal("cat", pose="wave")) + d.g(0, 0, .8, super_key()) + d.g(190, 0, .95, d.animal("bear", pose="wave")), "Ana and Bo wave. The super key shines between them."))
