(
t = { |freq = 440| SinOsc.ar(freq) * 0.2 }.play;
"cleanup_evalfile: synth t playing at 440 Hz".postln;
)
