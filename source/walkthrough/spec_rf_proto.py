INTRO = """
The remote-code maths, with no hardware in it, so it also runs in the tests and the simulator. It turns a recorded radio signal into a code (learning), checks whether a remote is fixed-code or rolling, makes new remote IDs, and turns a code back into the exact pulse times to transmit.

How these remotes send a code: the transmitter is either on or off (OOK). Each bit is one "on" pulse then one "off" pulse. A short on + long off = 0; a long on + short off = 1. After all the bits comes a short closing pulse (the "trailer") and a long silence (the "gap"), then the whole code repeats for as long as the button is held.
"""

BLOCKS = [
('Header and limits', 1, 7, """
The comments describe the code style above, and say rolling-code remotes (KeeLoq, HCS301), which change their code on every press, are detected and reported. An "off" longer than 4000 µs (4 ms) counts as the gap between copies; a code needs at least 12 bits.
"""),
('Median', 10, 15, """
The middle value of a list once sorted (or the average of the two middle values). Used instead of an average because one bad reading can't pull it off.
"""),
('Splitting a recording into copies', 18, 33, """
The recording is a list of (level, length in µs). Every long silence ends one copy of the code. A copy is kept only if it starts with an "on" pulse and has an odd number of pulses (bit pairs plus the trailer). Noise before the first "on" is skipped. It returns the copies and the gap lengths.
"""),
('Decoding one copy', 36, 55, """
Pairs up the pulses into bits. Needs at least 12 bits. For each pair, if on and off are too similar in length (ratio between 0.55 and 1.8) it isn't this kind of code, so give up. Otherwise longer on = 1, longer off = 0. It also returns the typical short and long pulse lengths (medians) and the trailer.
"""),
('Learning: the strongest code in a recording', 58, 76, """
Decodes every copy and counts how often each code appears. The most common one wins. It returns the code with its bits, length, how many copies were heard (`repeats`), typical short, long, trailer and gap lengths, and how many different codes were heard (`variants`). No gap heard → 10 000 µs assumed.
"""),
('Fixed or rolling?', 79, 88, """
Compares two presses of the same button: identical = **fixed** (can be copied). Different and 60+ bits long = **rolling**. Otherwise, more than 4 bits different = rolling; a few bits different = **noisy** (a bad capture, try again).
"""),
('Making a new remote ID', 91, 110, """
Keeps the button bits and replaces the remote's ID with random bits, so the controller becomes a new remote of the same type. For the usual 24-bit EV1527 code, only the first 20 bits (the ID) may change; within those, the bits START and STOP share are replaced. For other lengths, every shared bit counts as ID. START and STOP get the same new ID.
"""),
('Both buttons together (WEN pairing)', 113, 122, """
Makes the code a remote sends when ON and OFF are pressed together: the ID bits stay the same and each button bit is 1 if it is 1 in either code (a logical OR).
"""),
('Building the pulses to send', 125, 136, """
Turns a code into the list of on/off times the RMT plays: for each bit, long-on/short-off (1) or short-on/long-off (0); then the trailer and the gap (capped at 30 ms). Repeated `frames` times.
"""),
('Pulses for testing', 139, 145, """
Turns a plain list of durations into (level, duration) pairs, alternating on and off. Used by the tests and the simulator to feed `analyze` a made-up recording.
"""),
('Short description', 148, 151, """
A compact description for the log and web page: bits, short/long times and the gap, for example `24b te343/1065 gap10ms`.
"""),
('Codes without a fob', 154, 172, """
- **`PREDATOR_NOFOB`**: the button values and timing of the 1527 fob that works with your Predator 5000, read from it on 2026-12-06: START (ON) = 0100, STOP (OFF) = 1000, short 343 µs, long 1065 µs.
- **`WEN_NOFOB`**: the same for the WEN DF452iX remote, read from your learned WEN fob on 2026-12-14: ON = 0001, OFF = 0010, short about 335 µs, long about 950 µs. Not yet tried as a new remote ID on a real WEN.
- **`NOFOB`** looks the right one up by make (`pred` or `wen`); other generators have no known values.
- **`make_codes`** picks a random 20-bit ID (not all 0s or all 1s), adds each button of the chosen make's 4 bits to make two 24-bit codes, and fills in the timing: trailer = one short pulse, gap = 31 short pulses (about 10.6 ms), the normal EV1527 pattern.
"""),
]
