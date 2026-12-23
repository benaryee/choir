// The trial player's sound: every note is played on the device, from short
// recordings of single piano notes, at the moment the music reaches it.
// Nothing is streamed, so a song can be played the moment its score has been
// read, and each voice has a volume of its own.

import type { Timeline } from "../types";
import { secondsAt, writtenLength } from "./timeline";

const SUNG = ["soprano", "alto", "tenor", "bass"] as const;
/** A voice someone sings. */
export type Sung = (typeof SUNG)[number];
/** What can be turned up and down: the four voices, and the chords under them. */
export type Track = Sung | "chords";
export const TRACKS: Track[] = [...SUNG, "chords"];

/** Each voice's notes as the server lists them: [start, length, pitch], in quarter notes. */
export type VoiceNotes = Partial<Record<Sung, [number, number, number][]>>;

// One note to play: when it starts and how long it lasts, in seconds of the
// music at its written speed, and its pitch as a MIDI note number.
interface Sounding {
  at: number;
  length: number;
  pitch: number;
}

// Where each track sits between the left ear (-1) and the right (1), as a
// choir stands: sopranos to the left, basses to the right.
const PLACE: Record<Track, number> = { soprano: -0.55, alto: -0.2, tenor: 0.2, bass: 0.55, chords: 0 };

// How far ahead of the music notes are handed to the audio clock. A hidden
// page is only woken about once a second, so it has to look further ahead.
const AHEAD_SHOWN = 0.4;
const AHEAD_HIDDEN = 3;
const TICK_MS = 50;
// A note already under way when the music starts there is only worth
// striking if this much of it is left.
const WORTH_STRIKING = 0.2;
// How quickly a note dies away once it is let go, and when everything is stopped.
const RELEASE = 0.09;
const HUSH = 0.03;

// The recordings: one piano note every minor third, named by MIDI number.
const RECORDINGS = Object.entries(
  import.meta.glob("../assets/piano/*.mp3", { eager: true, query: "?url", import: "default" }) as Record<
    string,
    string
  >
)
  .map(([path, url]) => ({ pitch: Number(path.match(/(\d+)\.mp3$/)?.[1]), url }))
  .filter((recording) => Number.isFinite(recording.pitch))
  .sort((a, b) => a.pitch - b.pitch);

interface Recording {
  pitch: number;
  buffer: AudioBuffer;
  /** Seconds of silence at the front of the recording, skipped when it is played. */
  lead: number;
}

function leadingSilence(buffer: AudioBuffer): number {
  const samples = buffer.getChannelData(0);
  const limit = Math.min(samples.length, Math.floor(buffer.sampleRate * 0.2));
  for (let i = 0; i < limit; i++) {
    if (Math.abs(samples[i]) > 0.004) return Math.max(0, i / buffer.sampleRate - 0.002);
  }
  return 0;
}

/** The notes each track plays, in seconds, from the server's list and the song's timeline. */
function tracksFrom(notes: VoiceNotes, timeline: Timeline): Record<Track, Sounding[]> {
  const out = { soprano: [], alto: [], tenor: [], bass: [], chords: [] } as Record<Track, Sounding[]>;
  for (const voice of SUNG) {
    out[voice] = (notes[voice] ?? [])
      .map(([start, length, pitch]) => {
        const at = secondsAt(start, timeline);
        return { at, length: secondsAt(start + length, timeline) - at, pitch };
      })
      .sort((a, b) => a.at - b.at);
  }

  // The chords: what the choir is singing at the start of each bar, and half
  // way through a bar of four beats or more, struck together and held.
  const moments: number[] = [];
  timeline.measures.forEach((start, index) => {
    const end = timeline.measures[index + 1] ?? timeline.length;
    moments.push(start);
    if (end - start >= 4) moments.push(start + (end - start) / 2);
  });
  moments.forEach((moment, index) => {
    const at = secondsAt(moment, timeline);
    const until = secondsAt(moments[index + 1] ?? timeline.length, timeline);
    const pitches = new Set<number>();
    for (const voice of SUNG) {
      const sung = out[voice].find((note) => note.at <= at + 0.02 && note.at + note.length > at + 0.02);
      if (sung) pitches.add(sung.pitch);
    }
    for (const pitch of pitches) out.chords.push({ at, length: until - at, pitch });
  });
  return out;
}

export class LiveEngine {
  readonly duration: number;
  /** Which voices the song has notes for. */
  readonly voices: Sung[];
  /** Called when the music runs out. */
  onEnded: (() => void) | null = null;

  private readonly context: AudioContext;
  private readonly gains: Record<Track, GainNode>;
  private readonly tracks: Record<Track, Sounding[]>;
  private recordings: Recording[] = [];
  // Where each track's next unplayed note is.
  private next: Record<Track, number> = { soprano: 0, alto: 0, tenor: 0, bass: 0, chords: 0 };
  private playing = new Set<{ source: AudioBufferSourceNode; envelope: GainNode }>();
  // While the music plays: a moment on the audio clock and where the music was then.
  private anchor: { clock: number; music: number } | null = null;
  private position = 0;
  private rate = 1;
  private timer: number | null = null;

  constructor(notes: VoiceNotes, timeline: Timeline) {
    this.tracks = tracksFrom(notes, timeline);
    this.voices = SUNG.filter((voice) => this.tracks[voice].length > 0);
    this.duration = writtenLength(timeline);

    const Context = window.AudioContext ?? (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    this.context = new Context();
    // Five things sounding at once would overload the output: the sum is
    // turned down, and a compressor catches what still pokes out.
    const squeeze = this.context.createDynamicsCompressor();
    squeeze.threshold.value = -14;
    squeeze.knee.value = 10;
    squeeze.ratio.value = 6;
    squeeze.attack.value = 0.003;
    squeeze.release.value = 0.25;
    const sum = this.context.createGain();
    sum.gain.value = 0.6;
    sum.connect(squeeze).connect(this.context.destination);

    this.gains = {} as Record<Track, GainNode>;
    for (const track of TRACKS) {
      const gain = this.context.createGain();
      const place = this.context.createStereoPanner();
      place.pan.value = PLACE[track];
      gain.connect(place).connect(sum);
      this.gains[track] = gain;
    }
  }

  /** Fetch the piano. `onProgress` hears how much of it has arrived, from 0 to 1. */
  async load(onProgress: (fraction: number) => void): Promise<void> {
    let arrived = 0;
    this.recordings = await Promise.all(
      RECORDINGS.map(async ({ pitch, url }) => {
        const response = await fetch(url);
        if (!response.ok) throw new Error(`The piano could not be fetched (${response.status})`);
        const buffer = await this.context.decodeAudioData(await response.arrayBuffer());
        onProgress(++arrived / RECORDINGS.length);
        return { pitch, buffer, lead: leadingSilence(buffer) };
      })
    );
  }

  get isPlaying(): boolean {
    return this.anchor !== null;
  }

  /** Where the music is, in seconds at its written speed. */
  now(): number {
    if (!this.anchor) return this.position;
    const elapsed = Math.max(0, this.context.currentTime - this.anchor.clock);
    return Math.min(this.duration, this.anchor.music + elapsed * this.rate);
  }

  async play(): Promise<void> {
    if (this.anchor || this.recordings.length === 0) return;
    // A phone only lets sound start from inside a tap, which is where this is called.
    await this.context.resume();
    // A second tap while the first was still waking the sound up got here first.
    if (this.anchor) return;
    this.start(this.position >= this.duration - 0.05 ? 0 : this.position);
  }

  pause(): void {
    if (!this.anchor) return;
    this.position = this.now();
    this.halt();
  }

  seek(seconds: number): void {
    const target = Math.max(0, Math.min(seconds, this.duration));
    if (this.anchor) {
      this.halt();
      this.start(target);
    } else {
      this.position = target;
    }
  }

  setRate(rate: number): void {
    if (rate === this.rate) return;
    const at = this.now();
    const wasPlaying = this.anchor !== null;
    if (wasPlaying) this.halt();
    this.rate = rate;
    this.position = at;
    if (wasPlaying) this.start(at);
  }

  /** How loud a track is, from 0 (silent) to 1. */
  setLevel(track: Track, level: number): void {
    this.gains[track].gain.setTargetAtTime(level, this.context.currentTime, 0.02);
  }

  /** Stop for good and give the audio device back. */
  close(): void {
    this.halt();
    this.onEnded = null;
    void this.context.close();
  }

  private start(music: number): void {
    // A breath before the first note, so it is not clipped by the start-up.
    this.anchor = { clock: this.context.currentTime + 0.08, music };
    for (const track of TRACKS) {
      const notes = this.tracks[track];
      let index = notes.findIndex((note) => note.at >= music - 1e-6);
      if (index < 0) index = notes.length;
      this.next[track] = index;
      // Notes begun before this moment and still held are struck now.
      for (const note of notes.slice(0, index)) {
        const left = note.at + note.length - music;
        if (left >= WORTH_STRIKING) this.strike(track, { at: music, length: left, pitch: note.pitch });
      }
    }
    this.tick();
    this.timer = window.setInterval(() => this.tick(), TICK_MS);
  }

  private halt(): void {
    this.anchor = null;
    if (this.timer !== null) window.clearInterval(this.timer);
    this.timer = null;
    const at = this.context.currentTime;
    for (const { source, envelope } of this.playing) {
      envelope.gain.cancelScheduledValues(at);
      envelope.gain.setTargetAtTime(0, at, HUSH);
      source.stop(at + 0.25);
    }
    this.playing.clear();
  }

  private tick(): void {
    if (!this.anchor) return;
    const music = this.now();
    if (music >= this.duration) {
      this.position = this.duration;
      this.halt();
      this.onEnded?.();
      return;
    }
    const until = music + (document.hidden ? AHEAD_HIDDEN : AHEAD_SHOWN) * this.rate;
    for (const track of TRACKS) {
      const notes = this.tracks[track];
      while (this.next[track] < notes.length && notes[this.next[track]].at < until) {
        this.strike(track, notes[this.next[track]++]);
      }
    }
  }

  private strike(track: Track, note: Sounding): void {
    if (!this.anchor) return;
    // The recording nearest in pitch, played a little fast or slow to land on the note.
    const recording = this.recordings.reduce((best, each) =>
      Math.abs(each.pitch - note.pitch) < Math.abs(best.pitch - note.pitch) ? each : best
    );
    const when = Math.max(this.context.currentTime, this.anchor.clock + (note.at - this.anchor.music) / this.rate);
    const letGo = when + note.length / this.rate;

    const source = this.context.createBufferSource();
    source.buffer = recording.buffer;
    source.playbackRate.value = 2 ** ((note.pitch - recording.pitch) / 12);
    const envelope = this.context.createGain();
    envelope.gain.setValueAtTime(1, when);
    envelope.gain.setTargetAtTime(0, letGo, RELEASE);
    source.connect(envelope).connect(this.gains[track]);
    source.start(when, recording.lead);
    source.stop(letGo + RELEASE * 8);

    const entry = { source, envelope };
    this.playing.add(entry);
    source.onended = () => {
      this.playing.delete(entry);
      envelope.disconnect();
    };
  }
}
